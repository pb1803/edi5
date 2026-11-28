import json
from collections import Counter

path = "data/raw/preflight_dataset.jsonl"
target_repo = "tiangolo/fastapi"

DENYLIST_KEYWORDS = [
    "development versions", "minimum versions", "cleanup artifacts",
    "publish", "zizmor", "main",
]

def is_real_check(name):
    n = name.lower()
    return not any(kw in n for kw in DENYLIST_KEYWORDS)

check_counts = Counter()

with open(path, encoding="utf-8") as f:
    for line in f:
        rec = json.loads(line)
        if rec["repo"] != target_repo or rec["label"] != 1:
            continue
        for c in rec["checks"]:
            if c["conclusion"] in ("failure", "timed_out") and is_real_check(c["name"]):
                check_counts[c["name"]] += 1

print(f"Failed check names in {target_repo}, by frequency:")
for name, count in check_counts.most_common(20):
    print(f"  {name}: {count}")