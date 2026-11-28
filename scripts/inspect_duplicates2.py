import json
from collections import Counter, defaultdict

path = "data/raw/preflight_dataset.jsonl"

records = []
with open(path, encoding="utf-8") as f:
    for line in f:
        records.append(json.loads(line))

empty = [r for r in records if len(r["diff_text"]) == 0]
print(f"Empty diffs (0 chars): {len(empty)} records")
for r in empty[:5]:
    print(f"  {r['repo']} PR#{r['pr_number']}")

non_empty = [r for r in records if len(r["diff_text"]) > 0]
diff_map = defaultdict(list)
for r in non_empty:
    diff_map[r["diff_text"]].append((r["repo"], r["pr_number"]))

real_dupes = {d: refs for d, refs in diff_map.items() if len(refs) > 1}
dup_total = sum(len(refs) for refs in real_dupes.values())
print(f"\nGenuine non-empty duplicate diffs: {len(real_dupes)} unique diffs, {dup_total} records involved")

print("\n5 largest duplicate groups:")
for d, refs in sorted(real_dupes.items(), key=lambda x: -len(x[1]))[:5]:
    print(f"  {len(refs)} copies, {len(d)} chars — example refs: {refs[:4]}")
    print(f"    preview: {d[:150]!r}")