"""Run clips through engine/local_engine.py. Args: gap_seconds tail_seconds clip..."""

import os
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent.resolve()
HOME = Path(os.environ.get("PI_CALL_HOME") or Path.home() / ".local/share/pi-voice-call")
PYTHON = HOME / "venv/bin/python"


def run(clips, gap, tail, model=None):
    paths = [str(HERE / f"out/{c}.wav") for c in clips]
    extra = ["--model", model] if model else []
    child = subprocess.Popen(
        [str(PYTHON), str(HERE.parent / "engine/local_engine.py"), "--wav", *paths, "--gap", str(gap), *extra],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    )
    events, started, seconds = [], None, None
    for line in child.stdout:
        event = json.loads(line)
        if event["type"] == "ready":
            import wave

            seconds = sum(wave.open(p).getnframes() / wave.open(p).getframerate() for p in paths) + gap * len(paths)
            started = time.monotonic()
            import threading

            threading.Timer(seconds + tail, lambda: (child.stdin.write('{"type":"end"}\n'), child.stdin.flush())).start()
        else:
            events.append({**event, "t": round(time.monotonic() - started, 1) if started else 0})
    child.wait()
    return events


if __name__ == "__main__":
    for event in run(sys.argv[3:], float(sys.argv[1]), float(sys.argv[2])):
        if event["type"] != "stats":
            print(event)
