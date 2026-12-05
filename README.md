# Preflight v3
**An AI-Powered Predictive CI/CD Failure Detection and Intelligent Developer Assistance Platform**

## Scope and safety
Preflight combines statistical CI failure estimates (CodeBERT, TF-IDF) with deterministic static evidence. No submitted code is executed. The fallback exposes `probability_calibrated: false` and is not a true probability. Static findings can elevate `risk_level` without changing a calibrated model probability. Legacy V1/V2 state dictionaries load with first-window inference and are uncalibrated. Full-file input is required for reliable syntax analysis. The undefined-name check is a conservative heuristic, not a type checker. Risk scores do not replace CI. Never send private code to an endpoint you do not trust. Optional LLM receives rule IDs and severities, not source text, and only with explicit opt-in. Artifacts loaded by joblib must be trusted. Production serving needs authentication, rate limits, TLS and authorization before exposure; this is a local/demo deployment.

## Quickstart (Python 3.11, Node 22)
```sh
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
uvicorn api.main:app --reload
```
API docs: http://127.0.0.1:8000/docs. `/health`, `/predict`, `/static`, `/api/metrics`, optional original dataset routes. Example request `{"diff":"+x = 1"}`. For reliable syntax analysis add `"files":[{"path":"app.py","content":"def f(:"}]`. Filenames alone are accepted for backwards compatibility but cannot be analyzed as full files.

In another terminal:
```sh
cd frontend
npm install
npm run build
npm run dev
```
Open http://localhost:5173; the Vite dev proxy forwards API calls to port 8000. Restart the API after building to serve the production dashboard at `/`. Original dashboard source is `/legacy` (requires regenerating the local dataset bundle); original dataset APIs load lazily when JSONL and feature CSV files exist in `PREFLIGHT_DATA_DIR` (defaults to `data/processed`). The original dataset explorer is retained in `api/legacy_explorer.py` and original docs in `README-v1.md`.

## Models and training
Use the supplied trained CPU baseline artifact directory with `PREFLIGHT_ARTIFACT_DIR` or run `python -m scripts.train_v3 --data /path/to/preflight/data --out models/v3/new-run --baseline-only`. Output directory must not exist. Train/validation/test remain separate; the earlier validation half selects checkpoints, the later half compares identity, temperature and Platt calibration by stratified three-fold out-of-fold Brier score, chooses an out-of-fold F1 cutoff, and refits the selected transform. Test metrics are held-out, not training scores. Existing PR snapshots and labels may have temporal mismatch and bias; unseen-repository evaluation remains future work. CodeBERT V3 uses 510-token windows (128-token overlap), mean logit aggregation, at most 8 uniformly sampled windows per PR, two trainable encoder blocks plus head, weighted/focal loss comparison, 3 epochs max and early stopping. Very long PRs are sampled, not fully covered; API reports chunk coverage. GPU training is not yet verified; use the Colab notebook. Warm single-PR mean/p50/p95 latency is measured separately from HTTP/static analysis. Hybrid is the mean of raw CodeBERT and TF-IDF probabilities, then calibrated; XGBoost is a comparator and fallback.

For GPU install `pip install -r requirements-model.txt`. Open `notebooks/preflight_v3_train_hybrid.ipynb` in Colab; choose GPU, run all, mount Drive, and read the existing model-ready JSONL files. Writes only a unique new directory under `preflight/models/v3/`. Copy the entire selected run directory to local trusted storage. Set `PREFLIGHT_ARTIFACT_DIR` to that directory and optionally `PREFLIGHT_CKPT_PATH` (defaults to `codebert_v3.pt` inside it); keep calibration and model from same run. Set `PREFLIGHT_CALIBRATION_PATH` to the matching `calibration.json` (defaults to artifact directory). New calibration files bind to exact model SHA-256 hashes; mismatches result in raw, explicitly uncalibrated estimates. `/health/models` lazily loads models and reports which models and calibration methods are available. `PREFLIGHT_MODEL_NAME` defaults to `microsoft/codebert-base`. First startup with weights needs access to the Hugging Face model/tokenizer or cached files. Restart after changing artifacts. `PREFLIGHT_ENABLE_LLM=1` plus `OPENAI_API_KEY` opts in to explanations; `PREFLIGHT_LLM_BASE_URL` and `PREFLIGHT_LLM_MODEL` configurable.

### Measured CPU baseline (581 test records)
| Model | ROC-AUC | AP | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| TF-IDF + Logistic Regression | 0.7152 | 0.2784 | 0.3026 | 0.5542 | 0.3915 |
| XGBoost | 0.5968 | 0.2106 | 0.2800 | 0.1687 | 0.2105 |
V2 recorded validation ROC-AUC 0.728, AP 0.200 (different split; not directly comparable). V3 GPU/hybrid results pending actual Colab run. At threshold 0.5 both calibrated baselines predicted no failures, so the above cutoff was chosen using calibration data only. No fabricated hybrid results.

## VS Code
`cd vscode-extension && npm install && npm run compile`; open that directory in VS Code, use F5 with Extension Development Host (or package with `vsce`). Set `preflight.endpoint`; use `Preflight: Scan Active File` to manually approve a file scan. `preflight.autoScan` is disabled by default to avoid unintended code sharing; enable it for debounced edits/saves in a trusted workspace. Findings appear in Problems and hover; quick fixes offer reviewable bare-except replacement or guidance. Tracked files also send their saved Git diff for ML prediction; unsaved content is analyzed statically. Full-file scans without a diff are static-only.

## GitHub and container
Set repository Actions secret `PREFLIGHT_API_URL` to a reachable trusted HTTPS endpoint, not localhost. The PR workflow compares explicit base/head commit ranges, runs the trusted base checkout client, posts or updates one bot comment; same-repo PRs only, fork PRs intentionally skipped. CI tests Python and builds TypeScript. `docker compose up --build` serves the demo at http://127.0.0.1:8000; optionally set `PREFLIGHT_WITH_CODEBERT=1` before building. Mount artifacts and dataset read-only. Docker and hosted deployment require external environment verification.

## Demo
1. Start API; run dashboard with a clean diff, then a merge conflict or incomplete import.
2. Supply a complete Python file with a syntax error; inspect localized evidence and fixes.
3. Load measured TF-IDF artifacts and restart; compare statistical and static scores.
4. Open an extension development host, enable scanning, and inspect diagnostics. Fix, rescan, then open a same-repository PR targeting main with the API secret configured.

## Verification limitations
Python tests and CPU training ran locally. The original edi5 CI passed Python tests and both TypeScript builds. GPU and Docker execution remain required. The independent v3 repository is `pb1803/edi5` on `main`.

## Independent repository and V3 artifact replay
The independent v3 source is `pb1803/edi5` on `main`; original data and prior checkpoints remain in Google Drive. The legacy generated dataset bundle is excluded; regenerate it locally if needed.

The notebook clones fresh source, preserves Colab CUDA PyTorch, validates the Drive inputs and creates a unique run directory. Require `run_status.json` with `status: complete` and successful replay before deployment. Copy the complete run folder (checkpoint, both joblib models, calibration.json, metrics.json, training_log.json and run_status.json). Do not mix experiments. Example PowerShell:
```powershell
$env:PREFLIGHT_ARTIFACT_DIR = (Resolve-Path "models/v3/YOUR_RUN_ID").Path
$env:PREFLIGHT_CKPT_PATH = Join-Path $env:PREFLIGHT_ARTIFACT_DIR "codebert_v3.pt"
$env:PREFLIGHT_CALIBRATION_PATH = Join-Path $env:PREFLIGHT_ARTIFACT_DIR "calibration.json"
$env:PREFLIGHT_MODEL_NAME = "microsoft/codebert-base"
$env:PREFLIGHT_ENABLE_LLM = "0"
python -m scripts.evaluate_v3 --data "path/to/preflight/data"
uvicorn api.main:app --host 127.0.0.1 --port 8000
```
The replay command scores existing artifacts without fitting or modifying them. `/health` checks files, `/health/models` verifies actual lazy model loading. The calibrated prediction may be marked false if identity calibration was selected, or if artifacts are absent/incompatible. The F1 threshold is a validation-selected alert threshold, not a universal probability cutoff. Older flat Platt parameters remain compatible but have no hash provenance; use only matching artifacts.

The baseline metrics in `docs/baseline-metrics.json` describe the earlier completed CPU experiment, not the newly trained GPU model. The revised cross-validation baseline check is in `docs/calibration-validation.json`; it uses the same held-out 581 records with a different threshold-selection protocol, not a new independent test. GPU metrics are not yet available. Reported latency is environment-specific, excludes HTTP/static analysis, and is not a service-level guarantee. The test split is held out from fitting but has been examined in earlier experiments; a new external holdout is needed for unbiased future model selection.

## Faculty demonstration
The Docker image serves the redesigned dashboard and portable CPU models (TF-IDF + LR, XGBoost). The original trained TF-IDF vocabulary is represented by 64-bit hashed feature identifiers; weights are unchanged, and held-out prediction parity was checked on all 581 PRs (maximum absolute deviation 7.8e-16). Hashing avoids publishing literal vocabulary but is not a formal privacy guarantee. XGBoost uses its native JSON format with identical test scores. The original Drive checkpoints are untouched. The deployed calibration is from the original baseline run, with the separate later calibration experiment shown in the Model Laboratory. Public demo limits request sizes/rates and disables optional LLM; do not submit confidential code. The application is not production-hardened. V3 GPU training is pending.

`/health/demo` runs a fixed synthetic syntax-error and corrected example through the real predictor. The dashboard supports six scenarios and custom diffs.

## Repository intelligence and precommit CLI

See [sprint documentation](docs/REPOSITORY_INTELLIGENCE.md) for the measured tree benchmark, repository scanner, privacy boundaries, data expansion, and Colab workflow. Install the npm CLI locally: `cd cli && npm pack`, then `npm install -g ./preflight-ci-cli-0.4.0.tgz`. Use `preflight scan` inside a Git repository; inspect `preflight --help` for explicit server mode. The current ML predictor is diff-only, while the repository-aware learned model is still a separate training experiment.
