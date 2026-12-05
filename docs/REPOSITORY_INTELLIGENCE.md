# Repository intelligence sprint — December 5, 2026

## What is real

* Actual RF/XGBoost training on the original Drive splits: 2,535 / 561 / 581. Six matched configurations each, validation AP model selection, separate chronological Platt and F1 threshold blocks. Full metrics and curves in `tree-benchmark.json`.
* RF raw ROC-AUC 0.6011, XGB 0.4913. RF calibration has negative slope (rank reversal); XGB higher calibrated AP and F1, lower recall. Do not claim that either tree is universally superior. Previous TF-IDF serving remains the production statistical predictor. Benchmarked artifacts are portable numeric exports checked against the original models across all 581 test rows; no pickle is loaded by the comparator.
* Repository snapshots, Python AST, Python import and relative JS/TS graph, removed imported symbols/modules/declarations, secret and risky execution hints, manifest and workflow validation, transitive impact, introduced/existing/resolved findings. Partial coverage is explicitly reported. The repository analyzer does not run source or install dependencies. It is a bounded static prototype, not a full compiler, vulnerability auditor, or proof of CI success.
* Local CLI `@preflight-ci/cli` reads Git object snapshots and staged index. `npm test`, `npm pack` and install from tarball; public registry publish is not performed. Default local mode avoids source uploads and has a smaller rule set; explicit server mode sends source to the configured server. Never send confidential code to the academic public demo.
* Dashboard: Repository scanner and Tree comparison. Controlled Python, agentic and Web3 fixtures are deliberately labeled. External verification script uses pinned Click, OpenAI Swarm and Noble Hashes commits; these scans are not accuracy benchmarks or proof of actual CI failure.

## Reproduce experiments

```sh
python -m scripts.benchmark_trees --data /path/to/preflight/data --out /path/to/new-tree-run
python -m scripts.export_tree_models --run /path/to/new-tree-run --data /path/to/preflight/data --docs docs
python -m pytest -q
cd cli && npm test && npm pack
```

GPU: open `notebooks/preflight_repo_training.ipynb` in Colab, choose GPU, run with `EXPAND=False` for original V3. `EXPAND=True` obtains public exact-head CI labels and diffs, stores new records under `preflight/data-expanded/<run-id>`, deduplicates and builds a repository-disjoint holdout. GitHub token must be supplied through Colab Secrets or a secure prompt; never store a token in a notebook or GitHub commit. Original data/checkpoints are not overwritten. Dataset mining may be limited by API quotas, sparse failed labels, licenses, and coverage. Review raw diffs for secrets before any redistribution.

Repository-context learned model (not yet trained): use the new raw collected records with merge-base/head SHAs to construct 20 versioned features, seven legacy diff features plus 13 repository-structure/static-stage indicators. Requires complete supported-file coverage and enough independent labels. Compare matched diff-only versus context-augmented model on entirely unseen repositories. Run from repo root:

```sh
python -m scripts.build_context_dataset --records /path/to/new/records.jsonl --out /path/to/context-run --limit 1000
python -m scripts.train_context --data /path/to/context-run/context.jsonl --holdout-repo openai/swarm paulmillr/noble-hashes --out /path/to/context-model-run
```

Only after training and held-out evaluation should this context model be considered for serving. The current repository scan predicts using the existing diff-only model, not a context-trained classifier. Full multilingual semantics, dependency vulnerability advisories, graph learning and independent external holdout performance remain open research.

## Measured follow-up evidence

- Full integration workflow [47506863178](https://github.com/pb1803/edi5/actions/runs/47506863178) and Docker smoke test [47506863252](https://github.com/pb1803/edi5/actions/runs/47506863252) passed. The Docker image serves a real calibrated TF-IDF prediction and both comparator artifacts.
- Public repository scans: [47506799062](https://github.com/pb1803/edi5/actions/runs/47506799062). Click 110/112 supported files, 249 edges, 9 changes, 75 impacted; Swarm 270/270, 36 edges, 1 change, 0 impacted; ABIType 133/134, 224 edges, 6 changes, 0 impacted. Noble Hashes exceeded the download bound. These are functionality checks, not CI prediction accuracy.
- New exact-head mining [47507027291](https://github.com/pb1803/edi5/actions/runs/47507027291) collected 60 public diffs (56 pass, 4 fail) across five sources, generated 12 complete 20-feature vectors from 20 attempts (11 pass, 1 fail). Only sanitized numeric vectors and aggregate reports are published. Context model is not trained.
- Repository-disjoint exploratory benchmark: `python -m scripts.benchmark_repo_holdout --data DIR --out NEW_DIR`; report in `docs/repository-holdout.json`. Hash-ordered groups, 2274/644/749 train/validation/test, test repos Scrapy and Django REST Framework. Word TF-IDF ROC-AUC 0.5595, char TF-IDF 0.5470, RF 0.4816, XGB 0.4916, CPU hybrid 0.5480. Hybrid selected 75% text, 25% tree on validation. Negative Platt slope rejected in this protocol. No serving change; previously examined source dataset, not independent external validation.
- Render deployment Blueprint is committed for a separate free service on this branch. Deployment needs explicit workspace confirmation; old services remain untouched. GPU runtime and npm registry publication are not performed by these CI jobs.
