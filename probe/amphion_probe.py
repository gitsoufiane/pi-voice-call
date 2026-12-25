"""Run AmphionLive (MLX) in delegation mode on the shared cases. Args: bundle directory, label."""

import os
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).parent
HOME = Path(os.environ.get("PI_CALL_HOME") or Path.home() / ".local/share/pi-voice-call")
sys.path.insert(0, str(HOME / "AmphionLive/mac"))

import mlx.core as mx
import numpy as np
import soundfile as sf
from amphionlive_mlx.engine import AmphionLiveMLXEngine
from mlx_audio.stt.utils import load_audio

FRAME = 1280  # 80 ms at 16 kHz
RESULT = "result done\nAll 42 tests passed and nothing failed."


def run(engine, case, silence_seconds=14):
    session = engine.open_session(session_id=case["id"], mode="delegation", language="en")
    speech = np.array(load_audio(str(HERE / f"out/{case['id']}.wav"), sr=16_000), dtype=np.float32).squeeze()
    audio = np.concatenate([speech, np.zeros(16_000 * silence_seconds, dtype=np.float32)])
    speech_end = len(speech) / 16_000
    calls, replies, pcm, times = [], [], [], []
    first_voice = result_at = voice_after_result = None
    for offset in range(0, len(audio) - FRAME + 1, FRAME):
        now = (offset + FRAME) / 16_000
        out = engine.step_float32_frame(session, audio[offset : offset + FRAME])
        times.append(out.total_ms)
        if out.pcm_patches:
            pcm.extend(out.pcm_patches)
            if first_voice is None and now > speech_end:
                first_voice = round(now - speech_end, 2)
            if result_at is not None and voice_after_result is None and replies and now > result_at + 0.1:
                voice_after_result = round(now - result_at, 2)
        if out.reply_finished:
            replies.append(out.reply_text)
        for call in out.tool_calls:
            calls.append({"name": call.name, "arguments": call.arguments, "at_s": round(now - speech_end, 2)})
            if result_at is None:
                engine.queue_text_insert(session, "tool", RESULT)
                result_at = now
    if pcm:
        samples = np.frombuffer(b"".join(pcm), dtype="<i2")
        sf.write(HERE / f"out/{case['id']}.{sys.argv[2]}.reply.wav", samples, engine.output_sample_rate_hz)
    times = sorted(times[3:])
    return {
        "id": case["id"],
        "want_delegate": case["delegate"],
        "calls": calls,
        "replies": replies,
        "first_voice_s": first_voice,
        "voice_after_result_s": voice_after_result,
        "frame_ms_median": round(statistics.median(times), 1),
        "frame_ms_p95": round(times[int(len(times) * 0.95)], 1),
    }


if __name__ == "__main__":
    engine = AmphionLiveMLXEngine(sys.argv[1], talker_backend="mlx-audio", pair_listening=False)
    for case in json.loads((HERE / "cases.json").read_text()):
        print(json.dumps(run(engine, case)), flush=True)
    print(json.dumps({"peak_memory_gb": round(mx.get_peak_memory() / 1e9, 1)}))
