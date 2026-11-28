"""Preflight Dataset Explorer — read-only FastAPI backend.

Serves the REAL mined dataset (data/processed/{train,val,test}.jsonl plus
the hand-engineered XGBoost features in {train,val,test}_features.csv).

No ML/training logic lives here and nothing here modifies the dataset.
Run from the repo root:

    uvicorn api.main:app --reload
"""
import ast
import os
import csv
import json
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = Path(os.getenv("PREFLIGHT_DATA_DIR", str(ROOT / "data" / "processed")))
FRONTEND = ROOT / "frontend"

SPLITS = ("train", "val", "test")

FEATURE_COLUMNS = [
    "num_files_changed",
    "lines_added",
    "lines_deleted",
    "total_lines_changed",
    "touches_test_file",
    "num_file_extensions",
    "diff_char_length",
]

# label convention used by scripts/mine_data.py: 0 = CI passed, 1 = CI failed
LABEL_NAMES = {0: "PASS", 1: "FAIL"}


def _load_split(split: str) -> list[dict]:
    records = []
    with open(PROCESSED / f"{split}.jsonl", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            rec["split"] = split
            records.append(rec)
    return records


def _load_features() -> dict[tuple[str, int], dict]:
    feats: dict[tuple[str, int], dict] = {}
    for split in SPLITS:
        path = PROCESSED / f"{split}_features.csv"
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                key = (row["repo"], int(row["pr_number"]))
                feats[key] = {c: int(row[c]) for c in FEATURE_COLUMNS}
    return feats


print("Loading Preflight dataset into memory...")
RECORDS: list[dict] = [r for s in SPLITS for r in _load_split(s)]
FEATURES = _load_features()
BY_ID = {(r["repo"], int(r["pr_number"])): r for r in RECORDS}
print(f"Loaded {len(RECORDS)} records, {len(FEATURES)} feature rows.")


def sample_summary(rec: dict) -> dict:
    feat = FEATURES.get((rec["repo"], int(rec["pr_number"])), {})
    return {
        "repo": rec["repo"],
        "pr_number": rec["pr_number"],
        "label": rec["label"],
        "ci_outcome": LABEL_NAMES.get(rec["label"], str(rec["label"])),
        "created_at": rec.get("created_at"),
        "head_sha": rec.get("head_sha"),
        "split": rec.get("split"),
        **feat,
    }


def parse_checks(rec: dict) -> list[dict]:
    raw = rec.get("checks") or []
    if isinstance(raw, str):
        try:
            raw = ast.literal_eval(raw)
        except (SyntaxError, ValueError):
            return []
    if not isinstance(raw, list):
        return []
    return [
        {"name": c.get("name"), "conclusion": c.get("conclusion")}
        for c in raw
        if isinstance(c, dict)
    ]


app = FastAPI(title="Preflight Dataset Explorer API")


@app.get("/api/stats")
def stats():
    total = len(RECORDS)
    repos = sorted({r["repo"] for r in RECORDS})
    passed = sum(1 for r in RECORDS if r["label"] == 0)
    failed = sum(1 for r in RECORDS if r["label"] == 1)
    missing_label = sum(1 for r in RECORDS if r.get("label") is None)
    missing_diff = sum(1 for r in RECORDS if not (r.get("diff_text") or "").strip())
    seen_ids, dup_ids = set(), 0
    for r in RECORDS:
        key = (r["repo"], int(r["pr_number"]))
        if key in seen_ids:
            dup_ids += 1
        seen_ids.add(key)
    seen_diffs, dup_diffs = set(), 0
    for r in RECORDS:
        d = r.get("diff_text") or ""
        if d in seen_diffs:
            dup_diffs += 1
        seen_diffs.add(d)

    feat_rows = [FEATURES[k] for k in BY_ID if k in FEATURES]
    n_feat = len(feat_rows) or 1
    avg = lambda c: round(sum(f[c] for f in feat_rows) / n_feat, 1)

    by_split: dict[str, dict] = {}
    for split in SPLITS:
        rows = [r for r in RECORDS if r.get("split") == split]
        f = sum(1 for r in rows if r["label"] == 1)
        by_split[split] = {
            "samples": len(rows),
            "passed": sum(1 for r in rows if r["label"] == 0),
            "failed": f,
            "fail_rate": round(100 * f / len(rows), 1) if rows else 0.0,
        }

    return {
        "total_samples": total,
        "num_repositories": len(repos),
        "passed": passed,
        "failed": failed,
        "missing_label": missing_label,
        "fail_rate": round(100 * failed / total, 1) if total else 0.0,
        "avg_files_changed": avg("num_files_changed"),
        "avg_lines_added": avg("lines_added"),
        "avg_lines_deleted": avg("lines_deleted"),
        "quality": {
            "usable_samples": total - missing_diff - missing_label,
            "missing_diff": missing_diff,
            "missing_ci_outcome": missing_label,
            "duplicate_pr_ids": dup_ids,
            "duplicate_diffs": dup_diffs,
        },
        "by_split": by_split,
    }


@app.get("/api/repositories")
def repositories():
    out = []
    for repo in sorted({r["repo"] for r in RECORDS}):
        rows = [r for r in RECORDS if r["repo"] == repo]
        failed = sum(1 for r in rows if r["label"] == 1)
        out.append(
            {
                "repo": repo,
                "samples": len(rows),
                "passed": len(rows) - failed,
                "failed": failed,
                "fail_rate": round(100 * failed / len(rows), 1) if rows else 0.0,
            }
        )
    out.sort(key=lambda d: d["samples"], reverse=True)
    return out


@app.get("/api/samples")
def samples(
    repo: str | None = None,
    label: int | None = None,
    search: str | None = None,
    split: str | None = None,
    sort: str = "created_at",
    order: str = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
):
    rows = [sample_summary(r) for r in RECORDS]
    if repo:
        rows = [r for r in rows if r["repo"] == repo]
    if label is not None:
        rows = [r for r in rows if r["label"] == label]
    if split:
        rows = [r for r in rows if r.get("split") == split]
    if search:
        q = search.lower()
        rows = [
            r
            for r in rows
            if q in r["repo"].lower()
            or q in str(r["pr_number"])
            or q in (r.get("head_sha") or "").lower()
        ]
    if sort in sample_summary(RECORDS[0]):
        rows.sort(key=lambda r: (r.get(sort) is None, r.get(sort)),
                  reverse=(order == "desc"))
    total = len(rows)
    start = (page - 1) * page_size
    return {"total": total, "page": page, "page_size": page_size,
            "items": rows[start:start + page_size]}


@app.get("/api/samples/by-id")
def sample_detail(repo: str, pr_number: int):
    rec = BY_ID.get((repo, pr_number))
    if rec is None:
        raise HTTPException(status_code=404, detail="Sample not found")
    feat = FEATURES.get((repo, pr_number), {})
    diff = rec.get("diff_text") or ""
    return {
        **sample_summary(rec),
        "checks": parse_checks(rec),
        "num_checks": len(parse_checks(rec)),
        "diff_text": diff,
        "diff_lines": diff.count("\n") + (1 if diff else 0),
        "diff_preview_truncated": len(diff) > 200_000,
    }


@app.get("/api/features/schema")
def feature_schema():
    return {
        "source": "scripts/extract_features.py :: parse_diff_features",
        "model": "XGBoost baseline (scripts/train_xgboost.py)",
        "features": [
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


# Serve the explorer UI (frontend/index.html) at / — API routes above take precedence.
@app.get("/", include_in_schema=False)
def index():
    return FileResponse(FRONTEND / "index.html")
