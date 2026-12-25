import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
ready = next(r["at"] for r in rows if r.get("type") == "ready")
at = lambda r: (r["at"] - ready) / 1000
quiet = next(at(r) for r in rows if r.get("type") == "user_speaking" and not r["on"])
call = next(at(r) for r in rows if r.get("type") == "delegate")
ack = next(at(r) for r in rows if r.get("type") == "speaking")
res = next((at(r) for r in rows if r.get("sent", {}).get("type") == "result"), None)
spoken = next((at(r) for r in rows if res and at(r) > res and r.get("type") == "speaking_result"), None)
stats = [r for r in rows if r.get("type") == "stats"]
print(f"end of speech -> first voice {ack - quiet + 0.64:.1f}s, -> delegate {call - quiet + 0.64:.1f}s, Pi task {res - call:.1f}s, result -> voice {spoken - res if spoken else float('nan'):.1f}s")
print(f"paused {stats[-1]['paused']} frames; " if "paused" in stats[-1] else "", end="")
print(f"slow frames {stats[-1]['slow_frames']}/{stats[-1]['frames']} ({100 * stats[-1]['slow_frames'] / stats[-1]['frames']:.1f}%), worst after start {max(r['worst_ms'] for r in stats[1:])} ms")
