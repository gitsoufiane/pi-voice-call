"""Make test clips from real English speech: out/{fin,unf}N.wav. Arg: smart-turn parquet file."""

import io
import sys

import pyarrow.parquet as pq
import soundfile as sf

rows = [r for r in pq.read_table(sys.argv[1]).to_pylist() if r["language"] == "eng" and str(r["synthetic"]) != "True"]
for name, label in (("fin", "True"), ("unf", "False")):
    count = 0
    for row in rows[100:]:
        audio, rate = sf.read(io.BytesIO(row["audio"]["bytes"]), dtype="float32", always_2d=True)
        if str(row["endpoint_bool"]) == label and 2.0 < len(audio) / rate < 7:
            sf.write(f"out/{name}{count}.wav", audio.mean(axis=1), rate, subtype="PCM_16")
            count += 1
            if count == 4:
                break
    print(name, count)
