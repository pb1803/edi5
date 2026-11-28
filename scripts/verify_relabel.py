import json
from collections import Counter

path = "data/raw/preflight_dataset.jsonl"

# Job types that reflect dependency-compatibility/maintenance checks,
# not "is this PR's code correct" — excluded from the label decision.
DENYLIST_KEYWORDS = [
    "development versions",
    "minimum versions",
    "cleanup artifacts",
    "publish",
    "zizmor",
    "main",
]

def is_real_failure(check_name):
    name_lower = check_name.lower()
    return not any(kw in name_lower for kw in DENYLIST_KEYWORDS)

label_counts = Counter()

with open(path, encoding="utf-8") as f:
    for line in f:
        rec = json.loads(line)
        real_failures = [c for c in rec["failed_checks"] if is_real_failure(c)]
        new_label = 1 if real_failures else 0
        label_counts[new_label] += 1

total = sum(label_counts.values())
print("Recomputed label balance (canary/maintenance checks excluded):")
for label, count in sorted(label_counts.items()):
    name = "FAIL (1)" if label == 1 else "PASS (0)"
    print(f"  {name}: {count} ({100 * count / total:.1f}%)")
print(f"\nTotal: {total}")