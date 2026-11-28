# Preflight — Project Plan

## What this is
Preflight predicts whether a pull request is likely to break CI, using a
transformer model fine-tuned on real commit diffs — not a hand-engineered
feature classifier and not a zero-shot LLM prompt. It ships as a GitHub
Action that comments a risk score on new PRs.

## Why this approach (not just prompting an LLM)
Fine-tuned small models are the current industry direction for narrow,
high-frequency, latency-sensitive decisions like this one — cheaper and
faster per-prediction than calling a frontier model on every commit, once
specialized to the task. Part of the project's evaluation is proving this
empirically: fine-tuned model vs. a zero-shot LLM baseline, compared on
accuracy *and* cost/latency.

## Architecture
1. **Data mining** — GitHub REST API, 12 repos, 12-month window
2. **Baseline model** — XGBoost / logistic regression on hand-engineered diff features
3. **Fine-tuned model** — CodeBERT, fine-tuned on raw diff text (core deliverable)
4. **Evaluation** — fine-tuned vs. baseline vs. zero-shot LLM (accuracy + cost/latency)
5. **Serving API** — FastAPI wrapping the fine-tuned model
6. **GitHub Action** — posts risk score as a PR comment
7. **Stretch goal** — small LLM PR-review agent (SFT + DPO), explains risk in prose

## Milestones
- **Review 1 (mid-sem):** data pipeline complete, baseline trained and evaluated,
  fine-tuned model architecture in progress
- **Review 2 (end-sem):** fine-tuned model trained/evaluated, serving API + GitHub
  Action shipped and demoable; stretch goal if time allows

## Key design decisions (and why)
- **PR-level diffs, not single-commit diffs** — matches what the GitHub Action
  actually sees in production (train/serve consistency)
- **Chronological train/val/test split** — never random; the model must only
  ever be evaluated on PRs later than anything it trained on
- **Denylist-filtered CI labels** — excludes canary/maintenance checks
  (`Development Versions`, `Minimum Versions`, `check-labels`, etc.) that
  fail for reasons unrelated to code correctness
- **FastAPI-cap on dataset** — capped the largest repo to the second-largest
  repo's count, so one repo's style doesn't dominate training
- **Docs/lockfile-stripped diffs for the model** — `.md`/`.rst`/`.lock` files
  were bloating diff length without being code; stripped before tokenizing

## Known limitations (documented, not hidden)
- Fork-originated PRs are undercounted (GitHub API limitation on workflow-run
  linkage — worked around by mining from the PR side, but some historical
  gaps may remain)
- CodeBERT's 512-token limit means ~53% of code-only diffs are still
  truncated even after filtering — standard limitation for BERT-family
  code models, documented rather than solved via chunking (out of scope)
- Real, measured train/val distribution drift exists (CI failure patterns
  are not stationary over time) — noted as motivation for a future
  continuous-retraining loop, not fixed in v1

## Changelog
*(Claude updates this section whenever the plan itself changes — new
decisions, scope changes, anything that alters what's above.)*
- Initial plan established after mining/cleaning/baseline work — see progress.md for the full session-by-session trail.