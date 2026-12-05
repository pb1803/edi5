# Preflight — Engineering Project Logbook

Third-year major project | Status as of 5 December 2026 | Team of four

## Purpose and project scope

Predict CI/CD failure risk before code is pushed, detect concrete static findings, explain the affected files and pipeline stages, and assist developers with fixes. The original prototype is diff-focused; the next milestone is repository-aware analysis. No system can guarantee all failures will be detected.

## Completed work — reconstructed phase history

### Phase 1 — Problem definition and repository selection (up to mid-semester)

Identified delayed CI/CD feedback as the problem. Selected 12 established public Python repositories with pull-request activity and available CI checks: pytest, Scrapy, FastAPI, Click, Celery, Black, Poetry, Django REST Framework, Flask, Requests, SQLAlchemy and HTTPX. Selection emphasizes active development and available labels, not a proven ranking by contributor count.

### Phase 2 — Data mining and preprocessing (up to mid-semester)

Collected historical PR metadata, diffs and CI outcomes through GitHub APIs. Removed empty/duplicate changes, reduced source imbalance and filtered documentation/lockfile-only changes. Previous project counts: 5,303 raw → 5,164 cleaned → 4,442 source-balanced → 3,677 model-ready records. Chronological splits: 2,535 train, 561 validation, 581 test; 3,079 pass and 598 fail overall. Label 0 = pass, 1 = fail/timeout. Exact historical dates and individual authorship are to be filled by the team from evidence.

### Phase 3 — Model selection and experiments (post-mid-semester)

Selected CodeBERT for code-aware transfer learning, TF-IDF + Logistic Regression for a text baseline, and XGBoost for nonlinear structural features. Fine-tuned CodeBERT V1/V2; fitted CPU classifiers. Previous recorded validation ROC-AUC: V1 0.650, V2 0.728. Original held-out CPU ROC-AUC: TF-IDF 0.7152, XGBoost 0.5968. These are different splits from CodeBERT validation and not a direct ranking. Random Forest has not yet been benchmarked, so XGBoost superiority is unproven.

### Phase 4 — Integration and deployment

Built FastAPI, React dashboard, static rule engine, VS Code scaffold and GitHub Actions integration. Earlier public Railway smoke test verified the CPU models and API. Current hosting ownership/availability is not reverified. Existing models and data remain in Drive; V3 notebook source is accessible but a complete V3 GPU checkpoint is not present in the verified V3 folder.

## 5 December 2026 — Mentor feedback and next milestone

Mentor requested a measured Random Forest versus XGBoost comparison, explainable suspicious-change detection and real repository-level testing. GitHub pb1803/edi5 read/push/admin permission confirmed. Drive data and prior checkpoints located. New repo-intelligence branch created from main to preserve the existing prototype. No new RF or GPU results are claimed today.

## Day 1 — 5 December: comparison and repository foundation

ML owner: benchmark Random Forest and XGBoost on identical seven structural features, existing chronological splits, equal validation tuning budget, same calibration protocol. Export ROC/PR curves, confusion matrices, recall/F1, Brier, inference latency, fit time, model size, and held-out permutation importance. Use existing test for continuity and a fresh repository-disjoint holdout for final claims.

Repository owner: implement bounded read-only repository indexing at exact base/head SHAs, changed-file detection, Python import/dependency graph, workflow/manifest checks and transitive impact. Separate pre-existing findings from introduced/resolved findings. Never execute untrusted code in the scanner.

Data/GPU owner: audit CI labels against exact commit SHA, collect diverse new PRs (Python AI/agentic and TypeScript/Web3 as available), deduplicate, preserve splits and licensing; launch CodeBERT V3 on Colab GPU. Save independent run folders, checkpoint metadata and training logs. Do not treat CI failure labels as security labels.

UI/QA owner: design repository scan input, risk explanation, impacted file graph, model comparison charts, and test cases; document reproducible evidence.

## Day 2 — 6 December: integration and evaluation

Integrate real comparison JSON and repository analysis into the dashboard. Test on unseen real repository snapshots and controlled fault/fix pairs in owned or disposable fixtures. Report coverage, false positives, missed failures, stage-specific findings and latency. Evaluate V3/hybrid only if GPU training completes. Run CI and deploy a new isolated service if authorized hosting is available; verify public homepage and prediction responses. Keep old deployment untouched.

## Contribution and handover rules

Four members own independent workstreams: ML comparison, repository intelligence, data/GPU, and UI/QA. Each member reviews, runs and improves their own deliverable, commits from their own authenticated GitHub account, and opens a PR. Use truthful co-authorship only for actual collaboration. Do not fabricate commit authorship or dates. Each log entry includes date, owner, objective, changes, test evidence, commit/PR URL, result and blockers. Member names and handles are not yet supplied.

## Acceptance criteria

Measured RF/XGB comparison with no cherry-picking; repository-level commit scan with file coverage and impact paths; at least three repository/domain demonstrations with independent labels or controlled faults; live dashboard using real backend; reproducible data/model artifact metadata; tests and truthful project log. Full multi-language security and generalization remain future research.

## Evidence and project links

Repository: https://github.com/pb1803/edi5

Training notebook: https://github.com/pb1803/edi5/blob/main/notebooks/preflight_v3_train_hybrid.ipynb

Datasets: https://drive.google.com/drive/folders/1NY2sgS1oCV69bpE5dwNp3BEymKIxwHO3

Models: https://drive.google.com/drive/folders/1b-5ZcbhzKADkq5orBmYgaq3m2tKoTzBX

## Daily log entry template

Date and member:
Task / objective:
Implementation or research performed:
Files changed and commit/PR:
Verification command and result:
Evidence / artifact link:
Limitations or blockers:
Next step:

## 2026-12-05 — Repository intelligence implementation
- Trained RF and XGBoost on identical original chronological splits (2535/561/581) with six configurations each. RF raw ROC-AUC 0.6011, XGB 0.4913; calibrated F1 0.1423 and 0.1678 respectively. Negative RF calibration slope disclosed; existing deployed TF-IDF retained.
- Added bounded base/head snapshot scanning, cross-file import and dependency graph, transitive impact, introduced/pre-existing/resolved findings, pipeline stage attribution, portable comparison artifacts, dashboard, and npm staged-index CLI with privacy-first local mode.
- Local new-feature checks: 17 Python tests and 2 Node tests passed; CLI tarball built. TypeScript transpilation and notebook syntax checks passed. Full branch CI and deployment verification pending.
- Added exact-head CI-label mining, independent holdout preparation, 20-feature repository context dataset/training contracts, and GPU notebook. Expanded data/context model/GPU training not yet complete.

### 2026-12-05 — Verification and follow-up research
- GitHub integration suite and deployable Docker image passed; existing CPU prediction and new comparator endpoints verified in running image. Public scan evidence: Click 110 indexed, 75 potentially impacted; Swarm 270 indexed; ABIType 133 indexed. Noble Hashes exceeded scan bound. Public scan is not model accuracy evidence.
- Refined exact-head labeling using workflow runs only where no substantive exact-head check runs exist. Full data pilot: 60 labeled public diffs (56 pass, 4 fail); 12 complete numeric context vectors (11 pass, 1 fail). Insufficient context labels for learned model; no GPU training claimed.
- Trained repository-disjoint exploratory word/character TF-IDF, RF, XGB and validation-selected 75% text/25% tree CPU ensemble on 2,274 training PRs; 644 validation, 749 test. Test ROC-AUC 0.5595, 0.5470, 0.4816, 0.4916, 0.5480 respectively. Results disclose limited transfer/generalization. No replacement of existing serving model.
- Evidence: https://github.com/pb1803/edi5/actions/runs/47506799062 ; https://github.com/pb1803/edi5/actions/runs/47506863252 ; https://github.com/pb1803/edi5/actions/runs/47507027291 . New Render deployment configuration ready; workspace confirmation and actual GPU run remain outstanding.
