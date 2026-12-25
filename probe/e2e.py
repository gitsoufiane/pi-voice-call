"""End to end: real Pi (RPC mode) with the extension, a recorded request instead of the microphone."""

import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).parent.resolve()
sandbox = Path(tempfile.mkdtemp(prefix="voice-e2e-"))
for name in ["apple.txt", "banana.md", "cherry.py"]:
    (sandbox / name).write_text("sample\n")

clips = os.pathsep.join(str(HERE / f"out/{c}.wav") for c in sys.argv[1:] or ["e1"])
pi = subprocess.Popen(
    ["pi", "--mode", "rpc", "--no-session", "--no-extensions", "--thinking", "off", "-e", str(HERE.parent / "src/index.ts")],
    cwd=sandbox, env={**os.environ, "PI_CALL_WAV": clips, "PI_CALL_LOG": str(HERE / "out/e2e-events.jsonl")}, text=True,
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
)
lines = queue.Queue()
threading.Thread(target=lambda: [lines.put(x) for x in pi.stdout], daemon=True).start()
send = lambda message: (pi.stdin.write(json.dumps(message) + "\n"), pi.stdin.flush())
(HERE / "out/e2e-events.jsonl").unlink(missing_ok=True)
send({"type": "prompt", "message": "/call"})

started, last, settled = time.monotonic(), None, None
seen, steps, asked = False, 0, 0.0
log = lambda text: print(f"{time.monotonic() - started:6.1f}s  {text}", flush=True)
while time.monotonic() - started < 420:
    if settled and time.monotonic() - settled > 20:
        break
    try:
        event = json.loads(lines.get(timeout=1))
    except queue.Empty:
        continue
    kind = event.get("type")
    if kind == "extension_ui_request" and event.get("method") == "setWidget":
        view = " | ".join(x.strip() for x in event.get("widgetLines") or [])
        view = re.sub(r"call \d+:\d+", "call", view)
        if view != last:
            log("panel: " + view[:230])
            last = view
    elif kind == "extension_ui_request" and event.get("method") == "notify":
        log("notify: " + str(event.get("message"))[:300])
    elif kind == "extension_ui_request" and event.get("method") == "confirm":
        log("confirm: " + str(event.get("message"))[:300] + " -> no")
        send({"type": "extension_ui_response", "id": event["id"], "confirmed": False})
    elif kind == "message_update" and not seen:
        seen = True
        log(f"with call: first token {time.monotonic() - asked:.1f}s")
    elif kind == "message_end":
        m = event["message"]
        if m.get("role") == "user":
            asked = time.monotonic()
        if m.get("role") == "assistant":
            steps += 1
            if steps == 1:
                log(f"with call: first Pi answer part {time.monotonic() - asked:.1f}s after the request")
        content = m.get("content")
        text = content if isinstance(content, str) else " ".join(p.get("text") or p.get("name") or "" for p in content or [])
        log(f"pi {m.get('role')}: {text.strip()[:200]!r} {m.get('errorMessage') or ''}")
    elif kind == "agent_settled":
        settled = time.monotonic()
        log("pi settled")
log(f"with call: {steps} steps")
send({"type": "prompt", "message": "/call hangup"})
time.sleep(1)
pi.stdin.close()
print("files left:", sorted(p.name for p in sandbox.iterdir()))
try:
    pi.wait(10)
except subprocess.TimeoutExpired:
    pi.kill()
print("stderr:", pi.stderr.read()[-600:])
