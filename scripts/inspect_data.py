import sys
import json
from collections import Counter

path = sys.argv[1] if len(sys.argv) > 1 else "data/raw/preflight_dataset.jsonl"

repo_counts = Counter()
label_counts = Counter()

with open(path, encoding="utf-8") as f:
    for line in f:
        rec = json.loads(line)
        repo_counts[rec["repo"]] += 1
        label_counts[rec["label"]] += 1

print(f"Reading: {path}\n")
print("Records per repo:")
for repo, count in repo_counts.most_common():
    print(f"  {repo}: {count}")

total = sum(label_counts.values())
print("\nLabel balance:")
for label, count in sorted(label_counts.items()):
    name = "FAIL (1)" if label == 1 else "PASS (0)"
    print(f"  {name}: {count} ({100 * count / total:.1f}%)")

print(f"\nTotal: {total}")