# Preflight — Progress Log

## Session 1 — Project setup
- Finalized project direction: fine-tuned CI-risk classifier (core),
  LLM PR-review agent as stretch goal
- Named project "Preflight"
- Repo skeleton created, Python venv set up, GitHub token configured

## Session 2 — Initial data mining
- First mining script built (workflow-run based)
- Found and fixed a major bug: fork-originated PRs weren't being captured
  (GitHub API limitation) — rewrote mining to work from the PR side instead

## Session 3 — Label quality
- Found labels were inflated by canary/maintenance CI checks
  (`Development Versions`, `Minimum Versions`, etc.) that fail for reasons
  unrelated to code correctness
- Built and verified a denylist filter — fail rate corrected from 38.4% to
  a realistic 14.1% on the initial 2-repo sample

## Session 4 — Full-scale mining (12 repos)
- Scaled to all 12 target repos: 5,303 raw records, 21.9% fail rate
- Diagnosed the higher-than-expected rate: found a second mislabeling
  source specific to `tiangolo/fastapi` (`check-labels`, a PR-label bot
  check, not a code check) — added to denylist, relabeled in place
  (no re-mining needed, since full check data was stored per record)
- Corrected dataset: 5,303 records, 15.3% fail rate, 0 mislabels confirmed

## Session 5 — Cleaning, capping, splitting
- Dropped 21 broken (empty) diffs, deduplicated 118 repeated PR diffs
  (reopened PRs) → 5,164 clean records
- Capped `tiangolo/fastapi` from 1,509 → 787 records (matching the
  second-largest repo) to prevent one repo dominating the dataset →
  4,442 records, 15.2% fail rate
- Chronological train/val/test split (70/15/15 by date): train 3,109
  (16.5% fail), val 666 (10.2%), test 667 (14.4%)

## Session 6 — Baseline model
- Extracted 7 hand-engineered features per diff (size, files touched,
  test-file touched, etc.)
- Logistic regression: ROC-AUC 0.48 (barely above chance)
- Diagnosed why: confirmed genuine train/val distribution drift — CI
  failure patterns shift over time per repo (e.g. `scrapy`'s fail rate
  dropped from 17.5% in train's window to 3.1% in val's), not a weak
  feature set or a bug
- XGBoost: ROC-AUC 0.53 — modest improvement, confirms the limitation is
  the shallow features/drift, not model capacity
- Baseline conclusion: shallow diff statistics give weak signal — the
  expected and intended result, motivating the fine-tuned model

## Session 7 — Fine-tuned model setup (in progress)
- Set up Colab (T4 GPU confirmed), Drive-mounted persistent storage
- Loaded CodeBERT tokenizer, measured real token-length distribution:
  67.8% of diffs exceeded the 512-token limit, driven mostly by
  documentation (`.md`, `.rst`) and lockfiles, not code
- Verified and applied a denylist filter (strip `.md`/`.rst`/`.lock`
  sections from diffs) — reduced but did not eliminate truncation
  (53.6% still exceed 512 tokens on code-only content — documented as a
  known limitation, standard for BERT-family models)
- Dropped 574/105/86 records (train/val/test) that became empty after
  filtering — confirmed these were disproportionately low-risk PRs
  (7.4% fail rate vs. ~15% overall), so low-cost to drop
- Saved final model-ready splits to Drive: train 2,535 (18.1% fail),
  val 561 (10.2%), test 581 (14.3%)
- **Paused here** for Review 1 prep — next step on resume: build the
  `PreflightDataset` PyTorch class and confirm the sanity check
  (`input_ids`/`attention_mask` shapes, real-token count)

## Session 8 — Review 1 prep
- Built plan.md, progress.md, README.md
- Built a progress showcase page for the mid-sem review