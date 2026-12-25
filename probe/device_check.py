"""Exercise the microphone and speaker code with fake streams: no recording, no sound."""

import os
import sys
import types
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent.resolve()
HOME = Path(os.environ.get("PI_CALL_HOME") or Path.home() / ".local/share/pi-voice-call")
sys.path[:0] = [str(HERE.parent / "engine"), str(HOME / "AmphionLive/mac")]


class FakeStream:
    latency = 0.02

    def __init__(self, callback, blocksize, **_):
        self.callback, self.blocksize = callback, blocksize

    def start(self):
        pass

    def close(self):
        pass


sys.modules["sounddevice"] = types.SimpleNamespace(InputStream=FakeStream, OutputStream=FakeStream)
import local_engine  # noqa: E402

audio = local_engine.DeviceAudio(48_000)
audio.play(np.full(4800, 0.1, dtype=np.float32), 48_000)
assert audio.pending()
speaker = np.zeros((960, 1), dtype=np.float32)
for _ in range(5):
    audio.output.callback(speaker, 960, None, None)
assert not audio.pending(), "playback did not drain"
for _ in range(4):
    audio.input.callback(np.zeros((320, 1), dtype=np.float32), 320, None, None)
assert audio.frame().shape == (1280,)
audio.play(np.ones(100, dtype=np.float32), 48_000)
audio.stop_playback()
assert not audio.pending()
local_engine.PROTOCOL.write("device code: ok, echo canceller on=%s\n" % audio.aec.enabled)
