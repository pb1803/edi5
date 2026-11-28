import json
from collections import Counter

path = "data/raw/preflight_dataset.jsonl"

check_name_counts = Counter()

with open(path, encoding="utf-8") as f:
    for line in f:
        rec = json.loads(line)
        if rec["label"] == 1:
            for name in rec["failed_checks"]:
                check_name_counts[name] += 1

print("Failed check names, by frequency:")
for name, count in check_name_counts.most_common():
    print(f"  {name}: {count}")