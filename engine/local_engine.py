"""Local voice engine for pi-voice-call (AmphionLive on MLX).

Speaks JSON lines with the Pi extension.
Out: ready, user_speaking, turn, speaking, speaking_result, say, delegate, stats, error.
In:  progress, result, mute, set, end.

--wav FILE... replaces the microphone and speaker with recorded audio (for tests).
"""

import argparse
import collections
import ctypes
import json
import os
import queue
import sys
import threading
import time
from pathlib import Path

# Libraries print to stdout; keep the real stdout for the protocol only.
PROTOCOL = os.fdopen(os.dup(1), "w", buffering=1)
os.dup2(2, 1)

HOME = Path(os.environ.get("PI_CALL_HOME") or Path.home() / ".local/share/pi-voice-call")
sys.path[:0] = [str(Path(__file__).resolve().parent), str(HOME / "AmphionLive/mac")]

import numpy as np  # noqa: E402

from turns import FRAME, QUIET_FRAMES, SpeechDetector, TurnGate  # noqa: E402

TURN_MODEL = "mlx-community/smart-turn-v3"
IDLE_FRAMES = 40  # pause the model after 3.2 s with nothing to hear or say
WAKE_SPEECH = 0.3  # lower than "talking", so a soft start still wakes the model
PREROLL_FRAMES = 6  # audio kept while paused, fed first on waking
DEAD_MIC_FRAMES = 40  # a real microphone never gives 3.2 s of exact zeros
REOPEN_EVERY = 25  # look for a changed microphone or speaker every 2 s


def emit(event, /, **data):
    PROTOCOL.write(json.dumps({"type": event, **data}) + "\n")


def read_commands(commands):
    for line in sys.stdin:
        try:
            commands.put(json.loads(line))
        except json.JSONDecodeError:
            emit("error", message="invalid command")
    commands.put({"type": "end"})  # the extension went away


class WavAudio:
    """Recorded clips as the microphone, paced in real time; playback is only counted."""

    def __init__(self, clips, gap_seconds):
        from mlx_audio.stt.utils import load_audio

        gap = np.zeros(int(16_000 * gap_seconds), dtype=np.float32)
        parts = []
        for clip in clips:
            parts += [np.array(load_audio(clip, sr=16_000), dtype=np.float32).squeeze(), gap]
        self.audio = np.concatenate(parts)
        self.offset = 0
        self.next_at = time.monotonic()
        self.played_until = 0.0

    def frame(self):
        self.next_at += FRAME / 16_000
        time.sleep(max(0.0, self.next_at - time.monotonic()))
        chunk = self.audio[self.offset : self.offset + FRAME]
        self.offset += FRAME
        return np.pad(chunk, (0, FRAME - len(chunk)))

    def play(self, samples, rate):
        self.played_until = max(self.played_until, time.monotonic()) + len(samples) / rate

    def stop_playback(self):
        self.played_until = 0.0

    def pending(self):
        return self.played_until > time.monotonic()

    def close(self):
        pass


def default_devices():
    """The ids of the default microphone and speaker (macOS). PortAudio does not report a change."""
    core = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
    ids = []
    for selector in (b"dIn ", b"dOut"):
        address = (ctypes.c_uint32 * 3)(int.from_bytes(selector, "big"), int.from_bytes(b"glob", "big"), 0)
        value, size = ctypes.c_uint32(0), ctypes.c_uint32(4)
        core.AudioObjectGetPropertyData(1, address, 0, None, ctypes.byref(size), ctypes.byref(value))
        ids.append(value.value)
    return tuple(ids)


class DeviceAudio:
    """Default microphone and speaker with WebRTC echo cancellation."""

    def __init__(self, out_rate):
        import sounddevice
        from scipy.signal import resample_poly

        self.sd = sounddevice
        self.resample = resample_poly
        self.out_rate = out_rate
        self.ratio = out_rate // 16_000
        self.speaker = collections.deque()
        self.lock = threading.Lock()
        self.count = 0
        self.open()

    def open(self):
        from amphionlive_mlx.aec import EchoCanceller

        self.devices = default_devices()
        self.mic = queue.Queue(maxsize=500)
        self.reference = queue.Queue(maxsize=500)
        self.far = np.zeros(0, dtype=np.float32)
        self.input = self.sd.InputStream(samplerate=16_000, channels=1, blocksize=320, dtype="float32", callback=self._in)
        self.output = self.sd.OutputStream(
            samplerate=self.out_rate, channels=1, blocksize=320 * self.ratio, dtype="float32", callback=self._out
        )
        self.aec = EchoCanceller(delay_ms=int(round((self.input.latency + self.output.latency) * 1000)))
        if not self.aec.enabled:
            emit("error", message="echo cancellation is off; use headphones")
        self.input.start()
        self.output.start()

    def reopen(self):
        self.close()
        self.sd._terminate()  # PortAudio reads the device list only when it starts
        self.sd._initialize()
        self.open()

    def _in(self, data, _frames, _time, _status):
        try:
            self.mic.put_nowait(data[:, 0].copy())
        except queue.Full:
            pass

    def _out(self, out, frames, _time, _status):
        with self.lock:
            count = min(frames, len(self.speaker))
            for i in range(count):
                out[i, 0] = self.speaker.popleft()
        out[count:, 0] = 0
        try:
            self.reference.put_nowait(self.resample(out[:, 0], 1, self.ratio).astype(np.float32))
        except queue.Full:
            pass

    def frame(self):
        self.count += 1
        if self.count % REOPEN_EVERY == 0 and default_devices() != self.devices:
            self.reopen()
        try:
            return self.read()
        except queue.Empty:  # the microphone was unplugged
            self.reopen()
            return self.read()

    def read(self):
        chunks, size = [], 0
        while size < FRAME:
            chunk = self.mic.get(timeout=3)
            while self.far.size < chunk.size:
                try:
                    self.far = np.concatenate([self.far, self.reference.get(timeout=0.05)])
                except queue.Empty:
                    self.far = np.concatenate([self.far, np.zeros(chunk.size, dtype=np.float32)])
            chunks.append(self.aec.process(chunk, self.far[: chunk.size]))
            self.far = self.far[chunk.size :]
            size += chunk.size
        return np.concatenate(chunks)[:FRAME]

    def play(self, samples, _rate):
        with self.lock:
            self.speaker.extend(samples.tolist())

    def stop_playback(self):
        with self.lock:
            self.speaker.clear()

    def pending(self):
        return bool(self.speaker)

    def close(self):
        self.input.close()
        self.output.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="AmphionLive/AmphionLive-1.0-9B-MLX-4bit")
    parser.add_argument("--wav", nargs="+")
    parser.add_argument("--wait", type=float, default=3.5, help="longest pause inside an unfinished sentence, seconds")
    parser.add_argument("--speed", type=float, default=1.25)
    parser.add_argument("--voice", default="af_heart", help="Kokoro voice id")
    parser.add_argument("--no-idle-pause", action="store_true", help="run the model during silence too")
    parser.add_argument("--gap", type=float, default=12.0, help="silence after each test clip, seconds")
    args = parser.parse_args()

    from amphionlive_mlx.engine import AmphionLiveMLXEngine
    from huggingface_hub import snapshot_download
    from mlx_audio.vad import load as load_vad

    commands = queue.Queue()
    threading.Thread(target=read_commands, args=(commands,), daemon=True).start()

    started = time.monotonic()
    model_dir = snapshot_download(args.model, local_files_only=True)
    engine = AmphionLiveMLXEngine(model_dir, talker_backend="mlx-audio", pair_listening=False)
    session = engine.open_session("pi", mode="delegation", language="en", voice=args.voice)
    settings = {"speed": args.speed}
    synthesize = engine.talker.model.generate
    engine.talker.model.generate = lambda *a, **k: synthesize(*a, **{**k, "speed": settings["speed"]})
    session.drops_superseded_audio = True
    turn_model = load_vad(snapshot_download(TURN_MODEL, local_files_only=True))
    judge = lambda samples: turn_model.predict_endpoint(samples, sample_rate=16_000).probability
    judge(np.zeros(16_000, dtype=np.float32))  # warm up
    detector = SpeechDetector()
    heard = 0.0

    def detect(chunk):
        nonlocal heard
        heard = detector(chunk)
        return heard

    gate = TurnGate(detect, judge, args.wait)
    rate = engine.output_sample_rate_hz

    def play_patch(patch):
        audio.play(np.frombuffer(patch, dtype="<i2").astype(np.float32) / 32768.0, rate)

    session.on_audio = play_patch
    audio = WavAudio(args.wav, args.gap) if args.wav else DeviceAudio(rate)
    emit("ready", load_s=round(time.monotonic() - started, 1))

    muted, held, slow, frames, zeros = False, collections.deque(), 0, 0, 0
    speaking = False
    awaiting_audio = False
    result_pending = False
    idle, paused = 0, 0
    preroll = collections.deque(maxlen=PREROLL_FRAMES)
    worst = 0.0
    try:
        while True:
            while not commands.empty():
                command = commands.get()
                if command["type"] == "end":
                    return
                if command["type"] == "mute":
                    muted = bool(command.get("on"))
                elif command["type"] == "set":
                    gate.wait = command.get("wait", gate.wait)
                    settings["speed"] = command.get("speed", settings["speed"])
                    if "voice" in command:
                        session.talker["voice"] = command["voice"]
                elif command["type"] == "progress":
                    held.append(f"progress\n{command['text']}")
                elif command["type"] == "result":
                    status = "done" if command.get("ok", True) else "failed"
                    held.append(f"result {status}\n{command['text']}")

            chunk = audio.frame()
            zeros = 0 if chunk.any() else zeros + 1
            if zeros == DEAD_MIC_FRAMES and not args.wav:
                emit("error", message="the microphone gives no sound. Allow it for your terminal in System Settings > Privacy & Security > Microphone")
            if muted:
                chunk = np.zeros(FRAME, dtype=np.float32)
            hear = gate.step(chunk, audio.pending(), session.thinker.active_reply is not None)
            if gate.talking != speaking and (gate.talking or gate.quiet >= QUIET_FRAMES):
                speaking = gate.talking
                emit("user_speaking", on=speaking)
            if gate.verdict is not None:
                emit("turn", finished=not gate.open, probability=round(gate.verdict, 2))
            if not hear:
                continue

            if held and not gate.open and gate.quiet >= QUIET_FRAMES:
                item = held.popleft()
                result_pending = item.startswith("result")
                engine.queue_text_insert(session, "tool", item)
                idle = -125  # stay awake 10 s more, so the model can speak about it

            # A duplex model hears every frame, also silence. Pausing it then leaves the GPU to Pi.
            busy = audio.pending() or session.thinker.active_reply is not None
            idle = 0 if busy or heard > WAKE_SPEECH else min(idle, IDLE_FRAMES) + 1
            frames += 1
            if idle > IDLE_FRAMES and not args.no_idle_pause:
                preroll.append(chunk)
                paused += 1
                if frames % 125 == 0:
                    emit("stats", slow_frames=slow, frames=frames, paused=paused, worst_ms=round(worst))
                    worst = 0.0
                continue
            for earlier in [*preroll, *hear[:-1]]:
                engine.step_float32_frame(session, earlier, playback_pending=False)
            preroll.clear()

            out = engine.step_float32_frame(session, chunk, playback_pending=audio.pending())
            if out.reply_started:
                awaiting_audio = True
            if awaiting_audio and out.pcm_patches:
                awaiting_audio = False
                emit("speaking")
            if result_pending and out.pcm_patches:
                result_pending = False
                emit("speaking_result")
            if out.yield_fired:
                audio.stop_playback()
            for patch in out.pcm_patches:
                play_patch(patch)
            if out.reply_finished and out.reply_text.strip():
                emit("say", text=out.reply_text.strip(), interrupted=bool(out.yield_fired))
            for call in out.tool_calls:
                if call.name == "delegate":
                    emit("delegate", text=call.arguments.get("text", ""), kind=call.arguments.get("kind", "task"))

            slow += out.total_ms > 80
            worst = max(worst, out.total_ms)
            if frames % 125 == 0:  # every 10 seconds
                emit("stats", slow_frames=slow, frames=frames, paused=paused, worst_ms=round(worst))
                worst = 0.0
    finally:
        audio.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # report the reason to the extension, then fail
        emit("error", message=f"{type(error).__name__}: {error}")
        raise
