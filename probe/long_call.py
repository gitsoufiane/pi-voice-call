"""How speed and memory change in a long call: feeds speech without pauses. Args: minutes clip..."""

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(os.environ.get("PI_CALL_HOME") or Path.home() / ".local/share/pi-voice-call")
sys.path.insert(0, str(HOME / "AmphionLive/mac"))

import mlx.core as mx  # noqa: E402
import numpy as np  # noqa: E402
from amphionlive_mlx.engine import AmphionLiveMLXEngine  # noqa: E402
from huggingface_hub import snapshot_download  # noqa: E402
from mlx_audio.stt.utils import load_audio  # noqa: E402

FRAME = 1280
engine = AmphionLiveMLXEngine(
    snapshot_download("AmphionLive/AmphionLive-1.0-9B-MLX-4bit", local_files_only=True),
    talker_backend="mlx-audio", pair_listening=False,
)
session = engine.open_session("long", mode="delegation", language="en")
gap = np.zeros(16_000 * 3, dtype=np.float32)
audio = np.concatenate([p for c in sys.argv[2:] for p in (np.array(load_audio(c, sr=16_000), dtype=np.float32).squeeze(), gap)])
frames, times, calls = int(float(sys.argv[1]) * 60 / 0.08), [], 0
for i in range(frames):
    start = (i * FRAME) % (len(audio) - FRAME)
    began = time.perf_counter()
    out = engine.step_float32_frame(session, audio[start : start + FRAME], playback_pending=False)
    times.append((time.perf_counter() - began) * 1000)
    calls += len(out.tool_calls)
    if (i + 1) % 750 == 0:
        t = np.array(times[-750:])
        print(f"minute {(i + 1) // 750}: median {np.median(t):.0f} ms, over 80 ms {np.mean(t > 80):.1%}, memory {mx.get_peak_memory() / 1e9:.1f} GB, tasks {calls}", flush=True)
