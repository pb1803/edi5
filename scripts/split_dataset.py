import json

IN_PATH = "data/processed/preflight_capped.jsonl"
TRAIN_PATH = "data/processed/train.jsonl"
VAL_PATH = "data/processed/val.jsonl"
TEST_PATH = "data/processed/test.jsonl"

TRAIN_FRAC = 0.70
VAL_FRAC = 0.15
# remaining 0.15 goes to test

records = []
with open(IN_PATH, encoding="utf-8") as f:
    for line in f:
        records.append(json.loads(line))

records.sort(key=lambda r: r["created_at"])

n = len(records)
train_end = int(n * TRAIN_FRAC)
val_end = train_end + int(n * VAL_FRAC)

splits = {
    "train": records[:train_end],
    "val": records[train_end:val_end],
    "test": records[val_end:],
}

paths = {"train": TRAIN_PATH, "val": VAL_PATH, "test": TEST_PATH}

for name, recs in splits.items():
    with open(paths[name], "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")

    fails = sum(1 for r in recs if r["label"] == 1)
    dates = [r["created_at"] for r in recs]
    print(f"{name}: {len(recs)} records, {100*fails/len(recs):.1f}% fail rate")
    print(f"  date range: {min(dates)} -> {max(dates)}")