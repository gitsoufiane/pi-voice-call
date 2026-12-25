"""Score Smart Turn v3 on real (not synthetic) English speech with turn-end labels. Arg: parquet file."""

import io
import sys

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf
from mlx_audio.vad import load
from scipy.signal import resample_poly

model = load("mlx-community/smart-turn-v3")
table = pq.read_table(sys.argv[1]).to_pylist()
rows = [r for r in table if r["language"] == "eng" and str(r["synthetic"]) != "True"]
scores = []
for row in rows[:1500]:
    audio, rate = sf.read(io.BytesIO(row["audio"]["bytes"]), dtype="float32", always_2d=True)
    audio = audio.mean(axis=1)
    if rate != 16_000:
        audio = resample_poly(audio, 16_000, rate).astype(np.float32)
    scores.append((model.predict_endpoint(audio, sample_rate=16_000).probability, str(row["endpoint_bool"]) == "True"))
done = [p for p, end in scores if end]
going = [p for p, end in scores if not end]
print(f"{len(scores)} clips: {len(done)} finished, {len(going)} not finished")
for threshold in (0.5, 0.7, 0.9, 0.95, 0.98):
    fast = sum(p >= threshold for p in done) / max(1, len(done))
    cut = sum(p >= threshold for p in going) / max(1, len(going))
    print(f"threshold {threshold}: finished turns answered fast {fast:.0%}, unfinished turns cut off early {cut:.0%}")
