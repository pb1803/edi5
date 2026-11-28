import json
import random
from collections import defaultdict

RANDOM_SEED = 42
IN_PATH = "data/processed/preflight_clean.jsonl"
OUT_PATH = "data/processed/preflight_capped.jsonl"
CAP = 787  # matches pytest-dev/pytest, the second-largest repo — only fastapi exceeds this

random.seed(RANDOM_SEED)

records = []
with open(IN_PATH, encoding="utf-8") as f:
    for line in f:
        records.append(json.loads(line))

by_repo = defaultdict(list)
for r in records:
    by_repo[r["repo"]].append(r)

final = []
for repo, recs in sorted(by_repo.items(), key=lambda x: -len(x[1])):
    if len(recs) <= CAP:
        final.extend(recs)
        print(f"{repo}: {len(recs)} (under cap, kept as-is)")
        continue

    passes = [r for r in recs if r["label"] == 0]
    fails = [r for r in recs if r["label"] == 1]
    fail_ratio = len(fails) / len(recs)

    target_fails = round(CAP * fail_ratio)
    target_passes = CAP - target_fails

    sampled = random.sample(fails, min(target_fails, len(fails))) + \
              random.sample(passes, min(target_passes, len(passes)))
    final.extend(sampled)
    print(f"{repo}: capped {len(recs)} -> {len(sampled)} (fail ratio preserved at ~{fail_ratio:.1%})")

with open(OUT_PATH, "w", encoding="utf-8") as f:
    for r in final:
        f.write(json.dumps(r) + "\n")

print(f"\nFinal capped dataset: {len(final)} records written to {OUT_PATH}")