"""Decides which microphone frames the voice model hears, and when your turn is over.

You pause while explaining. After a short pause a turn model judges from your voice whether
you finished. If not, the voice model does not hear the longer silence, so it takes the parts
as one turn, for up to "wait" seconds.
"""

import collections

import numpy as np

RATE = 16_000
FRAME = 1280  # 80 ms
SPEECH = 0.5  # speech probability that counts as talking
OVER_VOICE_RMS = 0.02  # while the voice talks, also require this level: leftover echo sounds like speech
QUIET_FRAMES = 8  # you are "quiet" after 640 ms
KEPT_PAUSE_FRAMES = 3  # how much of a mid-sentence pause the model hears (240 ms)
CHECK_FRAMES = 6  # quiet time (480 ms) before asking whether your sentence is finished
ONSET_FRAMES = 2  # skipped audio that is still fed when you go on, so a soft first sound is not lost
# On LiveKit's eot-bench (real English calls) this ends 65% of finished turns early and cuts off 4% of pauses.
TURN_DONE = 0.55
TURN_MODEL = "neilonix88/DuplexTurn"
TURN_REVISION = "6a27d9c27e9a06edd3d9828b8773257bd5d91732"
TURN_FILE = "weights/duplexturn-nano/onnx/duplexturn_nano_eou_int8.onnx"


class SpeechDetector:
    """Silero, run on 512-sample windows cut from 80 ms frames."""

    def __init__(self):
        import torch
        from silero_vad import load_silero_vad

        self.tensor = torch.from_numpy
        self.model = load_silero_vad(onnx=True)
        self.rest = np.zeros(0, dtype=np.float32)

    def __call__(self, chunk):
        samples = np.concatenate([self.rest, chunk.astype(np.float32)])
        count = len(samples) // 512
        self.rest = samples[count * 512 :]
        return max(float(self.model(self.tensor(samples[i * 512 : (i + 1) * 512].copy()), RATE)) for i in range(count))


class TurnJudge:
    """DuplexTurn Nano: how likely it is that the speaker finished, from the last 6 s of audio."""

    SAMPLES = 6 * RATE

    def __init__(self, path):
        import librosa
        import onnxruntime

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 4
        self.session = onnxruntime.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        self.filters = librosa.filters.mel(sr=RATE, n_fft=400, n_mels=80)
        self.window = np.hanning(401)[:-1].astype(np.float32)

    def features(self, audio):
        """Whisper's log-mel spectrogram, with silence added in front of short audio."""
        audio = np.asarray(audio, dtype=np.float32)[-self.SAMPLES :]
        audio = np.pad(np.pad(audio, (self.SAMPLES - len(audio), 0)), 200, mode="reflect")
        frames = np.lib.stride_tricks.sliding_window_view(audio, 400)[::160][: self.SAMPLES // 160]
        power = np.abs(np.fft.rfft(frames * self.window, axis=1)) ** 2
        mel = np.log10(np.maximum(self.filters @ power.T, 1e-10))
        return ((np.maximum(mel, mel.max() - 8.0) + 4.0) / 4.0).astype(np.float32)

    def __call__(self, audio):
        logits = self.session.run(None, {"mel": self.features(audio)[None]})[0][0]
        odds = np.exp(logits - logits.max())
        return float(odds[0] / odds.sum())


class TurnGate:
    def __init__(self, detect, judge, wait):
        self.detect, self.judge, self.wait = detect, judge, wait
        self.open = False  # you are in the middle of a turn
        self.quiet = QUIET_FRAMES
        self.silent = 0
        self.audio = collections.deque(maxlen=TurnJudge.SAMPLES // FRAME)  # what the turn model hears
        self.skipped = collections.deque(maxlen=ONSET_FRAMES)
        self.verdict = None  # probability that the turn is finished, on the frame it was judged

    def step(self, chunk, voice_playing=False, voice_busy=False):
        """Takes one frame. Returns the frames the voice model must hear now, oldest first."""
        self.verdict = None
        self.talking = self.detect(chunk) > SPEECH
        if voice_playing and float(np.sqrt(np.mean(chunk**2))) < OVER_VOICE_RMS:
            self.talking = False
        self.quiet = 0 if self.talking else self.quiet + 1
        if self.talking:
            self.open, self.silent = True, 0
        elif self.open:
            self.silent += 1
        if self.open:
            self.audio.append(chunk)
            if self.silent == CHECK_FRAMES:
                self.verdict = float(self.judge(np.concatenate(self.audio)))
                self.open = self.verdict < TURN_DONE
            if self.silent > self.wait * RATE / FRAME:
                self.open = False
            if not self.open:
                self.audio.clear()
            elif self.silent > KEPT_PAUSE_FRAMES and not (voice_playing or voice_busy):
                self.skipped.append(chunk)
                return []
        frames = [*(self.skipped if self.talking else ()), chunk]
        self.skipped.clear()
        return frames
