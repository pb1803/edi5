import json
from collections import Counter

path = "data/raw/preflight_dataset.jsonl"

NEW_DENYLIST_KEYWORDS = [
    "development versions", "minimum versions", "cleanup artifacts",
    "publish", "zizmor", "main", "check-labels",
]

def is_real_check(name, denylist):
    n = name.lower()
    return not any(kw in n for kw in denylist)

overall = Counter()
fastapi = Counter()

with open(path, encoding="utf-8") as f:
    for line in f:
        rec = json.loads(line)
        real = [c for c in rec["checks"] if is_real_check(c["name"], NEW_DENYLIST_KEYWORDS)]
        conclusions = [c["conclusion"] for c in real]
        if "failure" in conclusions or "timed_out" in conclusions:
            new_label = 1
        elif "success" in conclusions:
            new_label = 0
        else:
            new_label = None

        if new_label is not None:
            overall[new_label] += 1
            if rec["repo"] == "tiangolo/fastapi":
                fastapi[new_label] += 1

print("Overall, with check-labels excluded:")
total = sum(overall.values())
for label, count in sorted(overall.items()):
    print(f"  {'FAIL' if label else 'PASS'}: {count} ({100*count/total:.1f}%)")

print("\nfastapi only, with check-labels excluded:")
ftotal = sum(fastapi.values())
for label, count in sorted(fastapi.items()):
    print(f"  {'FAIL' if label else 'PASS'}: {count} ({100*count/ftotal:.1f}%)")