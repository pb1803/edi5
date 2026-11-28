import json
from collections import defaultdict

path = "data/raw/preflight_dataset.jsonl"
counts = defaultdict(lambda: {"pass": 0, "fail": 0})

with open(path, encoding="utf-8") as f:
    for line in f:
        rec = json.loads(line)
        key = "fail" if rec["label"] == 1 else "pass"
        counts[rec["repo"]][key] += 1

print(f"{'repo':35s} {'total':>7} {'fail':>6} {'fail %':>8}")
for repo, c in sorted(counts.items()):
    total = c["pass"] + c["fail"]
    pct = 100 * c["fail"] / total if total else 0
    print(f"{repo:35s} {total:7d} {c['fail']:6d} {pct:7.1f}%")