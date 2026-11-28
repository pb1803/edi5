"""Export a static, real-data snapshot for the frontend.

Reads the ACTUAL dataset (data/processed/{train,val,test}.jsonl plus
*_features.csv) and writes frontend/data.bundle.js — a plain script that
sets window.PREFLIGHT_BUNDLE. The explorer loads this automatically when
the FastAPI backend is not running, so index.html works straight from
file:// with zero setup.

Aggregate numbers (stats, repos, quality, splits) are computed over ALL
4442 records. Only the browsable sample list is a stratified subset
(20 per repo, FAILs first so failures are represented), with diffs and
check lists truncated for size. Nothing is invented.

Run from the repo root:

    python scripts/export_frontend_bundle.py
"""
import csv
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
OUT = ROOT / "frontend" / "data.bundle.js"

SPLITS = ("train", "val", "test")
PER_REPO = 20          # browsable samples kept per repository
DIFF_TRUNC = 6000      # chars of diff_text kept per snapshot sample
MAX_CHECKS = 30        # CI checks kept per snapshot sample

FEATURE_COLUMNS = [
    "num_files_changed", "lines_added", "lines_deleted",
    "total_lines_changed", "touches_test_file",
    "num_file_extensions", "diff_char_length",
]


def main() -> None:
    records = []
    for split in SPLITS:
        with open(PROCESSED / f"{split}.jsonl", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rec = json.loads(line)
                    rec["split"] = split
                    records.append(rec)

    features: dict[tuple[str, int], dict] = {}
    for split in SPLITS:
        with open(PROCESSED / f"{split}_features.csv", newline="",
                  encoding="utf-8") as f:
            for row in csv.DictReader(f):
                features[(row["repo"], int(row["pr_number"]))] = {
                    c: int(row[c]) for c in FEATURE_COLUMNS
                }

    total = len(records)
    passed = sum(1 for r in records if r["label"] == 0)
    failed = sum(1 for r in records if r["label"] == 1)

    feat_rows = [features[(r["repo"], int(r["pr_number"]))] for r in records]
    n = len(feat_rows)
    avg = lambda c: round(sum(f[c] for f in feat_rows) / n, 1)

    by_repo: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_repo[r["repo"]].append(r)

    repositories = []
    for repo in sorted(by_repo):
        rows = by_repo[repo]
        f = sum(1 for r in rows if r["label"] == 1)
        repositories.append({
            "repo": repo, "samples": len(rows),
            "passed": len(rows) - f, "failed": f,
            "fail_rate": round(100 * f / len(rows), 1),
        })
    repositories.sort(key=lambda d: d["samples"], reverse=True)

    by_split = {}
    for split in SPLITS:
        rows = [r for r in records if r["split"] == split]
        f = sum(1 for r in rows if r["label"] == 1)
        by_split[split] = {
            "samples": len(rows),
            "passed": len(rows) - f, "failed": f,
            "fail_rate": round(100 * f / len(rows), 1) if rows else 0.0,
        }

    stats = {
        "total_samples": total,
        "num_repositories": len(by_repo),
        "passed": passed, "failed": failed,
        "fail_rate": round(100 * failed / total, 1),
        "avg_files_changed": avg("num_files_changed"),
        "avg_lines_added": avg("lines_added"),
        "avg_lines_deleted": avg("lines_deleted"),
        "quality": {
            "usable_samples": sum(
                1 for r in records
                if (r.get("diff_text") or "").strip()
                and r.get("label") is not None),
            "missing_diff": sum(
                1 for r in records if not (r.get("diff_text") or "").strip()),
            "missing_ci_outcome": sum(
                1 for r in records if r.get("label") is None),
            "duplicate_pr_ids": total - len(
                {(r["repo"], int(r["pr_number"])) for r in records}),
            "duplicate_diffs": total - len(
                {r.get("diff_text") or "" for r in records}),
        },
        "by_split": by_split,
    }

    # Stratified browsable subset: FAILs first, then newest — real records.
    snapshot = []
    for repo in sorted(by_repo):
        rows = sorted(by_repo[repo],
                      key=lambda r: (r["label"] != 1, r.get("created_at") or ""),
                      reverse=False)
        # FAILs (label==1) first, newest first within each outcome
        fails = sorted((r for r in rows if r["label"] == 1),
                       key=lambda r: r.get("created_at") or "", reverse=True)
        passes = sorted((r for r in rows if r["label"] != 1),
                        key=lambda r: r.get("created_at") or "", reverse=True)
        for r in (fails + passes)[:PER_REPO]:
            diff = r.get("diff_text") or ""
            checks = r.get("checks") or []
            if isinstance(checks, str):
                checks = []
            snapshot.append({
                "repo": r["repo"],
                "pr_number": r["pr_number"],
                "label": r["label"],
                "ci_outcome": "FAIL" if r["label"] == 1 else "PASS",
                "created_at": r.get("created_at"),
                "head_sha": r.get("head_sha"),
                "split": r["split"],
                **features[(r["repo"], int(r["pr_number"]))],
                "checks": [{"name": c.get("name"),
                            "conclusion": c.get("conclusion")}
                           for c in checks[:MAX_CHECKS]
                           if isinstance(c, dict)],
                "num_checks": len(checks),
                "diff_text": diff[:DIFF_TRUNC],
                "diff_preview_truncated": len(diff) > DIFF_TRUNC,
                "diff_char_length_full": len(diff),
                "diff_lines": diff.count("\n") + (1 if diff else 0),
            })

    bundle = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_samples": total,
            "snapshot_samples": len(snapshot),
            "per_repo": PER_REPO,
            "note": ("Aggregates cover all %d records; browsable list is a "
                     "stratified real-data subset (%d/repo, FAILs first). "
                     "Run the FastAPI backend for the full 1:1 explorer."
                     % (total, PER_REPO)),
        },
        "stats": stats,
        "repositories": repositories,
        "samples": snapshot,
        "schema": [
            {"name": "num_files_changed",
             "description": "Distinct file paths in 'diff --git' headers"},
            {"name": "lines_added",
             "description": "Lines starting with '+' (excluding '+++')"},
            {"name": "lines_deleted",
             "description": "Lines starting with '-' (excluding '---')"},
            {"name": "total_lines_changed",
             "description": "lines_added + lines_deleted"},
            {"name": "touches_test_file",
             "description": "1 if any changed path contains 'test', else 0"},
            {"name": "num_file_extensions",
             "description": "Distinct file extensions touched"},
            {"name": "diff_char_length",
             "description": "Raw diff_text length in characters"},
        ],
    }

    OUT.write_text("window.PREFLIGHT_BUNDLE = " + json.dumps(bundle) + ";",
                   encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB): "
          f"{len(snapshot)} snapshot samples from {total} real records.")


if __name__ == "__main__":
    main()
