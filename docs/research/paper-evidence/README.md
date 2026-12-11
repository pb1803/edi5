# Preflight paper evidence register

Evidence snapshot: 2026-12-11. Source revision `1510128420a41076844b40926c4714a00f0ce823`. This is a research evidence register, not a manuscript or newly trained model. Results were extracted from existing committed artifacts. Confusion-matrix-derived precision, recall, F1, accuracy and FPR were independently recomputed and checked against reported values (tolerance 1e-8). MCC and accuracy were derived where absent. Missing scores remain missing. See [metrics.csv](metrics.csv).

## Dataset lineage

Historical raw 5,303 → cleaned 5,164 → repository-balanced 4,442 → model-ready 3,677 (598 failures). Original chronological 2,535/561/581 (83 test failures). Repository-disjoint re-partition: 2,274/644/749 with 348/167/81 failures; 8/2/2 repos; original data previously examined. Context grouped: 490 rows, 102 failures, 440 development, 50 pypa/build test (13 failures). Domain candidate: 593 development (120 failures), 116 held-out (38 failures), 19/3 repositories. Separate frozen external tests: 116 natural PRs (12 failures), 120 AI/Web3 PRs (15 failures). Do not sum datasets: overlapping source records possible.

## Measured results

All matrices use rows actual pass/fail, columns predicted pass/fail. Metrics use failure as positive class. AP is not trapezoidal PR-AUC. Do not compare numbers across different test sets as if paired.

### historical_tree_monotonic

[Source artifact](../monotonic-calibration.json)

| Model | n | ROC-AUC | AP | Precision | Recall | F1 | FPR | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| random_forest | 581 | 0.6011 | 0.2079 | 0.2121 | 0.1687 | 0.1879 | 0.1044 | 0.1225 |
| xgboost | 581 | 0.4913 | 0.1709 | 0.2000 | 0.1446 | 0.1678 | 0.0964 | 0.1239 |

### historical_gpu

[Source artifact](../codebert-v3-gpu.json)

| Model | n | ROC-AUC | AP | Precision | Recall | F1 | FPR | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| tfidf | 581 | 0.7152 | 0.2784 | 0.2917 | 0.3373 | 0.3128 | 0.1365 | 0.1215 |
| xgboost | 581 | 0.5968 | 0.2106 | 0.2297 | 0.2048 | 0.2166 | 0.1145 | 0.1244 |
| codebert | 581 | 0.6680 | 0.3101 | 0.3058 | 0.4458 | 0.3627 | 0.1687 | 0.1249 |
| hybrid | 581 | 0.7158 | 0.2874 | 0.3077 | 0.3373 | 0.3218 | 0.1265 | 0.1205 |

### historical_repository_holdout

[Source artifact](../../repository-holdout.json)

| Model | n | ROC-AUC | AP | Precision | Recall | F1 | FPR | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| tfidf_word | 749 | 0.5595 | 0.1329 | 0.1068 | 0.8519 | 0.1898 | 0.8638 | 0.1405 |
| tfidf_char | 749 | 0.5470 | 0.1352 | 0.1173 | 0.7778 | 0.2039 | 0.7096 | 0.1527 |
| random_forest | 749 | 0.4816 | 0.1194 | 0.1082 | 0.9259 | 0.1938 | 0.9251 | 0.2006 |
| xgboost | 749 | 0.4916 | 0.1117 | 0.1055 | 0.7160 | 0.1838 | 0.7365 | 0.1321 |
| hybrid_cpu | 749 | 0.5480 | 0.1331 | 0.1106 | 0.8642 | 0.1961 | 0.8428 | 0.1483 |

### context_grouped

[Source artifact](../context-grouped.json)

| Model | n | ROC-AUC | AP | Precision | Recall | F1 | FPR | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| random_forest_diff_only | 50 | 0.7755 | 0.7208 | 0.2826 | 1.0000 | 0.4407 | 0.8919 | 0.2080 |
| random_forest_repository_context | 50 | 0.5613 | 0.2861 | 0.2857 | 0.9231 | 0.4364 | 0.8108 | 0.2130 |
| xgboost_diff_only | 50 | 0.6944 | 0.4812 | 0.3023 | 1.0000 | 0.4643 | 0.8108 | 0.2081 |
| xgboost_repository_context | 50 | 0.6247 | 0.3472 | 0.4545 | 0.3846 | 0.4167 | 0.1622 | 0.2130 |

### domain_candidate_holdout

[Source artifact](../domain-candidate-evaluation.json)

| Model | n | ROC-AUC | AP | Precision | Recall | F1 | FPR | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| random_forest_candidate | 116 | 0.6822 | 0.4779 | 0.4000 | 0.8947 | 0.5528 | 0.6538 | 0.2441 |
| xgboost_candidate | 116 | 0.6454 | 0.4251 | 0.3778 | 0.8947 | 0.5313 | 0.7179 | 0.2511 |
| random_forest_frozen | 116 | 0.4637 | 0.2988 | 0.1379 | 0.1053 | 0.1194 | 0.3205 | 0.2571 |
| xgboost_frozen | 116 | 0.4710 | 0.3270 | 0.3077 | 0.1053 | 0.1569 | 0.1154 | 0.2584 |

### domain_external_frozen

[Source artifact](../domain-external-evaluation.json)

| Model | n | ROC-AUC | AP | Precision | Recall | F1 | FPR | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| always_pass | 120 | — | — | 0.0000 | 0.0000 | 0.0000 | 0.0000 | — |
| primary | 120 | 0.6819 | 0.2600 | 0.2353 | 0.2667 | 0.2500 | 0.1238 | — |
| random_forest | 120 | 0.4730 | 0.1347 | 0.0370 | 0.0667 | 0.0476 | 0.2476 | — |
| xgboost | 120 | 0.4171 | 0.1131 | 0.0714 | 0.0667 | 0.0690 | 0.1238 | — |

### external_natural_pr

[Source artifact](../external-commit-evaluation.json)

| Model | n | ROC-AUC | AP | Precision | Recall | F1 | FPR | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ml | 116 | 0.5244 | 0.1898 | 0.1667 | 0.0833 | 0.1111 | 0.0481 | — |
| random_forest | 116 | 0.6811 | 0.2267 | 0.2000 | 0.1667 | 0.1818 | 0.0769 | — |
| xgboost | 116 | 0.5781 | 0.2394 | 0.3750 | 0.2500 | 0.3000 | 0.0481 | — |
| diff_static | 116 | — | — | 0.0000 | 0.0000 | 0.0000 | 0.0000 | — |
| complete_snapshot_static | 91 | — | — | 0.0000 | 0.0000 | 0.0000 | 0.0000 | — |
| complete_snapshot_ml | 91 | 0.5448 | 0.2207 | 0.2000 | 0.0833 | 0.1176 | 0.0506 | — |
| complete_snapshot_combined | 91 | — | — | 0.2000 | 0.0833 | 0.1176 | 0.0506 | — |

## Findings and constraints

- Historical RF negative Platt slope inverted score ordering. Prefer the explicitly positive-slope follow-up, not a claim that calibration improves ranking. Follow-up uses previously examined test data; exploratory.
- Repository-disjoint RF/XGB ROC-AUC below 0.5; no robust transfer demonstrated. RF alerts on 693 of 749 PRs (618 false alerts); XGB alerts on 550 (492 false alerts).
- GPU historical hybrid has best ROC-AUC of that run (0.7158); CodeBERT has best AP (0.3101) and F1 (0.3627). The deployed primary CPU model and research hybrid are not interchangeable.
- Context ablation uses identical 50 held-out pypa/build PRs, 7 vs 20 features. Context reduced AP for both tree families; XGB precision improved with recall trade-off. No proof context improves generalization. Context-only configuration missing.
- Natural PR evaluation: static alert detects no labeled failures; combined ML/static predictions identical to ML on 91 complete snapshots. Controlled fault detection is separate from natural CI outcome prediction.
- Domain candidates detect 34/38 held-out failures vs 4/38 for each frozen comparator. RF selected by development AP, not holdout. FPR 65.4% / 71.8% makes both unsuitable as blocking gates. Web3 has only 3 failures. Always-pass accuracy 67.2%. No production promotion.
- Historical labels are final/closed PR snapshots and may not match first pre-execution state. Exact-head expansion reduces mismatch but does not establish causal attribution. Historical denylist substring 'main' warrants audit, as do pagination, retries and timestamps. Keep data private where required.

## Checklist

- [x] Locate existing experimental artifacts and dataset counts.
- [x] Cross-check confusion-matrix metrics and consolidate into CSV.
- [x] Recover chronological, repository-disjoint, context, external and domain adaptation evidence.
- [x] Recover calibration comparison, original tree ROC/PR/reliability curves and permutation importance (tree-benchmark.json; historical nonmonotonic calibration caveat).
- [x] Recover historical training/latency/model size and GPU checkpoint metadata (not fresh standardized measurements).
- [ ] Regenerate publication figures from authoritative artifacts, distinguishing protocols.
- [ ] Obtain per-row out-of-sample predictions for paired uncertainty/ROC/PR, thresholds and bootstrap by repository; do not infer joint errors from separate matrices.
- [ ] Full source dataset audit: SHA, dates, duplicate groups, CI check filtering, class balance, repo counts, exact prediction timestamp.
- [ ] Context-only ablation and additional independent holdouts; repeated seeds; SHAP only if useful and model artifacts available.
- [ ] Matched end-to-end latency and memory measurements with documented hardware.
- [ ] Controlled fault/fix tests and independently labeled natural case studies; no causal claims from static alerts alone.
- [ ] Literature review: expand and verify bibliographic metadata; compare protocols, not raw scores.
- [ ] Draft manuscript after evidence review.

## Related-work starting sources

- BuildFAST (2020): https://ieeexplore.ieee.org/abstract/document/9286064/ — history-aware features and adaptive build outcome prediction.
- Predicting continuous integration build failures using evolutionary search (2020): https://www.sciencedirect.com/science/article/pii/S0950584920301579 — imbalanced prediction, alternative classifier approach.
- Why do builds fail? A conceptual replication study (2021): https://www.sciencedirect.com/science/article/pii/S0164121221000364 — cross-project evaluation and software metrics.
- Continuous Test Suite Failure Prediction (2021): https://cispa.de/en/research/publications/104367-continuous-test-suite-failure-prediction — test suite outcome prediction.
- A taxonomy for detecting and preventing temporal data leakage in machine learning-based build prediction (2026): https://doi.org/10.1371/journal.pone.0340167 — pre-build availability and temporal leakage.
- Is this build failure related to my patch? (2026): https://doi.org/10.1007/s10664-026-10874-8 — unrelated CI failures and label validity.
- Failure Prediction in CI/CD Pipelines Using XGBoost-Based Machine Learning (2026): https://ieeexplore.ieee.org/abstract/document/11600250 — direct comparator, not a novelty claim.
