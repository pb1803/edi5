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
Use the supplied trained CPU baseline artifact directory with `PREFLIGHT_ARTIFACT_DIR` or run `python -m scripts.train_v3 --data /path/to/preflight/data --out models/v3/new-run --baseline-only`. Output directory must not exist. Train/validation/test remain separate; the earlier validation half selects checkpoints, the later half fits Platt calibration and selects an F1 cutoff. Test metrics are held-out, not training scores. Existing PR snapshots and labels may have temporal mismatch and bias; unseen-repository evaluation remains future work. CodeBERT V3 uses 510-token windows (128-token overlap), mean logit aggregation, at most 8 uniformly sampled windows per PR, two trainable encoder blocks plus head, weighted/focal loss comparison, 3 epochs max and early stopping. Very long PRs are sampled, not fully covered; API reports chunk coverage. GPU training is not verified here.

For GPU install `pip install -r requirements-model.txt`. Open `notebooks/preflight_v3_train_hybrid.ipynb` in Colab; choose GPU, run all, mount Drive, and read the existing model-ready JSONL files. Writes only a unique new directory under `preflight/models/v3/`. Copy the entire selected run directory to local trusted storage. Set `PREFLIGHT_ARTIFACT_DIR` to that directory and optionally `PREFLIGHT_CKPT_PATH` (defaults to `codebert_v3.pt` inside it); keep calibration and model from same run. `PREFLIGHT_MODEL_NAME` defaults to `microsoft/codebert-base`. First startup with weights needs access to the Hugging Face model/tokenizer or cached files. Restart after changing artifacts. `PREFLIGHT_ENABLE_LLM=1` plus `OPENAI_API_KEY` opts in to explanations; `PREFLIGHT_LLM_BASE_URL` and `PREFLIGHT_LLM_MODEL` configurable.

### Measured CPU baseline (581 test records)
The measured CPU baseline metrics are included in `docs/baseline-metrics.json` and served by `/api/metrics` when no configured run metrics are present. The `metrics_source` field distinguishes the two. Published metrics do not imply that trained weights are loaded. Extract the trusted baseline archive saved separately under `preflight/models/v3/` in the project Google Drive to use its trained weights.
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
Python tests and CPU training ran locally. The source repository passed Python tests, Vite build and VS Code compilation in GitHub Actions. Docker and GPU training still require verification. The independent v3 repository is pb1803/edi5 on main; check GitHub Actions for current build results. The previous project is retained in pb1803/preflight.

## Repository provenance
Independent Git history; implementation imported from verified Preflight v3 commit `28460a15fcf242d4495687fa7fb96a72332dca4b`. The generated legacy dataset bundle is intentionally excluded; regenerate it from authorized local datasets with the preserved export script. Raw datasets, checkpoints and credentials remain outside Git.
