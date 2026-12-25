"""Score the turn model on LiveKit's eot-bench (real English calls), 480 ms into each pause.

Needs pyarrow and: hf download livekit/eot-bench-data --repo-type dataset --include 'data/en/*' --local-dir DIR
Args: DIR
"""

import io
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf
from huggingface_hub import hf_hub_download

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
from turns import CHECK_FRAMES, FRAME, RATE, TURN_FILE, TURN_MODEL, TURN_REVISION, TurnJudge  # noqa: E402

judge = TurnJudge(hf_hub_download(TURN_MODEL, TURN_FILE, revision=TURN_REVISION))
after = CHECK_FRAMES * FRAME / RATE
ends, pauses = [], []
for file in sorted(Path(sys.argv[1]).glob("data/en/*.parquet")):
    for row in pq.read_table(file).to_pylist():
        audio, _ = sf.read(io.BytesIO(row["audio"]["bytes"]), dtype="float32")
        for span in row["silence_spans"]:
            length = span["end"] - span["start"]
            if length > 5:
                continue
            # A pause shorter than the check is never cut off.
            score = judge(audio[: int((span["start"] + after) * RATE)]) if length >= after else 0.0
            (ends if span["label"] == "eot" else pauses).append(score)
print(f"{len(ends)} finished turns, {len(pauses)} pauses inside a turn")
for limit in (0.35, 0.45, 0.5, 0.55, 0.6):
    print(f"limit {limit}: answered early {np.mean(np.array(ends) >= limit):.1%}, cut off {np.mean(np.array(pauses) >= limit):.1%}")
