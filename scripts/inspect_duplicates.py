import json
from collections import Counter

path = "data/raw/preflight_dataset.jsonl"

diff_counts = Counter()
records = []

with open(path, encoding="utf-8") as f:
    for line in f:
        rec = json.loads(line)
        records.append(rec)
        diff_counts[rec["diff_text"]] += 1

duplicates = {d: c for d, c in diff_counts.items() if c > 1}
dup_total = sum(duplicates.values())
print(f"Exact duplicate diffs: {len(duplicates)} unique diffs repeated, {dup_total} total records involved")

# Diff length as a rough proxy for trivial/bot-generated PRs
lengths = sorted((len(r["diff_text"]), r["repo"], r["pr_number"]) for r in records)

print("\n10 shortest diffs (likely trivial or bot-generated):")
for length, repo, pr in lengths[:10]:
    print(f"  {repo} PR#{pr}: {length} chars")

print(f"\nMedian diff length: {lengths[len(lengths)//2][0]} chars")