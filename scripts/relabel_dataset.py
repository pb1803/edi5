import json
import os

path = "data/raw/preflight_dataset.jsonl"
tmp_path = path + ".tmp"

DENYLIST_KEYWORDS = [
    "development versions",
    "minimum versions",
    "cleanup artifacts",
    "publish",
    "zizmor",
    "main",
    "check-labels",
]

def is_real_check(name):
    n = name.lower()
    return not any(kw in n for kw in DENYLIST_KEYWORDS)

def determine_label(checks):
    real = [c for c in checks if is_real_check(c["name"])]
    conclusions = [c["conclusion"] for c in real]
    if "failure" in conclusions or "timed_out" in conclusions:
        return 1
    if "success" in conclusions:
        return 0
    return None

kept = 0
dropped = 0

with open(path, encoding="utf-8") as infile, open(tmp_path, "w", encoding="utf-8") as outfile:
    for line in infile:
        rec = json.loads(line)
        new_label = determine_label(rec["checks"])
        if new_label is None:
            dropped += 1
            continue
        rec["label"] = new_label
        outfile.write(json.dumps(rec) + "\n")
        kept += 1

os.replace(tmp_path, path)
print(f"Relabeled: {kept} kept, {dropped} dropped (no real check signal remaining)")