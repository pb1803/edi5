import json
from collections import defaultdict

path = "data/raw/preflight_dataset.jsonl"

DENYLIST_KEYWORDS = [
    "development versions", "minimum versions", "cleanup artifacts",
    "publish", "zizmor", "main",
]

def is_real_check(name):
    n = name.lower()
    return not any(kw in n for kw in DENYLIST_KEYWORDS)

stats = defaultdict(lambda: {"n": 0, "checks_sum": 0, "failed_sum": 0, "isolated": 0})

with open(path, encoding="utf-8") as f:
    for line in f:
        rec = json.loads(line)
        if rec["label"] != 1:
            continue
        real = [c for c in rec["checks"] if is_real_check(c["name"])]
        failed = [c for c in real if c["conclusion"] in ("failure", "timed_out")]
        s = stats[rec["repo"]]
        s["n"] += 1
        s["checks_sum"] += len(real)
        s["failed_sum"] += len(failed)
        if len(failed) == 1:
            s["isolated"] += 1

print(f"{'repo':35s} {'n_fail':>7} {'avg_checks':>11} {'avg_failed':>11} {'isolated%':>10}")
for repo, s in sorted(stats.items()):
    avg_checks = s["checks_sum"] / s["n"]
    avg_failed = s["failed_sum"] / s["n"]
    isolated_pct = 100 * s["isolated"] / s["n"]
    print(f"{repo:35s} {s['n']:7d} {avg_checks:11.1f} {avg_failed:11.1f} {isolated_pct:9.1f}%")