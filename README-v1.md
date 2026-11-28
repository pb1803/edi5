# Preflight

ML-powered CI risk prediction — fine-tuned code models, not just prompts.

## What it does
Preflight predicts whether a pull request is likely to break CI, using a
transformer model (CodeBERT) fine-tuned on real commit diffs. It's built
to ship as a GitHub Action that comments a risk score directly on new PRs,
before CI even finishes running.

## Progress dashboard

Open frontend/index.html in a browser to see the current pipeline status, dataset stats, and baseline results.

## Why fine-tuning, not just calling an LLM
For a narrow, high-frequency, latency-sensitive decision like this, a
small fine-tuned model is cheaper and faster per-prediction than calling
a frontier LLM on every commit. Part of this project's evaluation is
proving that empirically — fine-tuned model vs. a zero-shot LLM baseline,
compared on both accuracy and cost/latency, not just accuracy alone.

## Status
🔧 In progress — data pipeline and baseline model complete, fine-tuned
model in progress. See `progress.md` for the detailed build log and
`plan.md` for the full architecture and roadmap.

## Pipeline
`Data mining → Baseline model → Fine-tuned model → Evaluation →
Serving API → GitHub Action`

## Dataset
- 12 actively-maintained Python repos (requests, flask, click, fastapi,
  httpx, black, pytest, celery, scrapy, sqlalchemy, poetry, django-rest-framework)
- 12-month PR history, mined via the GitHub REST API
- 4,442 cleaned, deduplicated, chronologically-split records (15.2% fail rate)
- CI labels filtered to exclude non-code-correctness checks (dependency
  canaries, label bots) — see `plan.md` for the full list of data-quality
  fixes applied

## Repo structure