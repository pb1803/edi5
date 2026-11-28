import json

RAW_PATH = "data/raw/preflight_dataset.jsonl"
OUT_PATH = "data/processed/preflight_clean.jsonl"

records = []
with open(RAW_PATH, encoding="utf-8") as f:
    for line in f:
        records.append(json.loads(line))

before = len(records)

# Drop empty diffs — broken fetches, unsalvageable.
records = [r for r in records if len(r["diff_text"]) > 0]
after_empty_drop = len(records)

# Deduplicate exact-diff records, keeping the earliest (by created_at)
# copy of each unique diff.
records.sort(key=lambda r: r["created_at"])
seen_diffs = set()
deduped = []
for r in records:
    if r["diff_text"] in seen_diffs:
        continue
    seen_diffs.add(r["diff_text"])
    deduped.append(r)

after_dedup = len(deduped)

with open(OUT_PATH, "w", encoding="utf-8") as f:
    for r in deduped:
        f.write(json.dumps(r) + "\n")

print(f"Started with:        {before}")
print(f"After dropping empty diffs: {after_empty_drop} (-{before - after_empty_drop})")
print(f"After deduplication:  {after_dedup} (-{after_empty_drop - after_dedup})")
print(f"\nWrote cleaned dataset to {OUT_PATH}")