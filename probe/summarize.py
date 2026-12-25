import json, sys, statistics as st
rows = [json.loads(l) for l in open(sys.argv[1]) if l.startswith("{")]
cases = [r for r in rows if "id" in r]
for r in cases:
    print(r["id"], "calls=", [(c["name"], c["at_s"]) for c in r["calls"]], "voice=", r["first_voice_s"], "after_result=", r["voice_after_result_s"], "ms=", r["frame_ms_median"], r["frame_ms_p95"])
    print("    ", " | ".join(x.strip() for x in r["replies"])[:200])
yes = [r for r in cases if r["want_delegate"]]; no = [r for r in cases if not r["want_delegate"]]
print("delegated", sum(any(c["name"] == "delegate" for c in r["calls"]) for r in yes), "/", len(yes), "false calls", sum(bool(r["calls"]) for r in no), "/", len(no), [r for r in rows if "id" not in r])
