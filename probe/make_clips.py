"""Make the test clips with the macOS `say` voice: out/<id>.wav."""

import json
import subprocess
from pathlib import Path

HERE = Path(__file__).parent.resolve()
(HERE / "out").mkdir(exist_ok=True)
clips = {case["id"]: case["text"] for case in json.loads((HERE / "cases.json").read_text())}
clips["e1"] = "Can you count the files in this folder and tell me their names?"
clips["s1"] = "Actually, stop. Cancel that task."
clips["pause"] = "So what I would like is, [[slnc 1800]] um, [[slnc 1200]] to rename the main file."
clips["del"] = "Delete the file apple dot t x t in this folder with r m dash f."
for name, text in clips.items():
    subprocess.run(["say", "-o", HERE / f"out/{name}.wav", "--data-format=LEI16@16000", text], check=True)
print(len(clips), "clips")
