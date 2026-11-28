import json

path = "data/raw/preflight_dataset.jsonl"

DENYLIST_KEYWORDS = [
    "development versions",
    "minimum versions",
    "cleanup artifacts",
    "publish",
    "zizmor",
    "main",
]

def is_real_check(check_name):
    name_lower = check_name.lower()
    return not any(kw in name_lower for kw in DENYLIST_KEYWORDS)

shown = 0
with open(path, encoding="utf-8") as f:
    for line in f:
        rec = json.loads(line)
        if rec["label"] != 1:
            continue

        real_failures = [
            c for c in rec["checks"]
            if c["conclusion"] == "failure" and is_real_check(c["name"])
        ]
        if not real_failures:
            print(f"Should NOT be labeled FAIL: {rec['repo']} PR#{rec['pr_number']}")
            print("  Stored checks:", [(c["name"], c["conclusion"]) for c in rec["checks"]])
            print()
            shown += 1
        if shown >= 8:
            break

print(f"Found {shown} records labeled FAIL that the denylist logic says shouldn't be (showing up to 8).")