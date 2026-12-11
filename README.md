# UnifyCI
**AI-powered predictive CI/CD failure detection and repository intelligence**

UnifyCI is a research-backed developer intelligence platform; its Preflight CLI is a tool for reviewing actual Git changes before committing and inspecting recent public GitHub commit history. No repository source is executed.

[Live application](https://preflight-repository-intelligence.onrender.com) · [API reference](https://preflight-repository-intelligence.onrender.com/docs) · [npm package](https://www.npmjs.com/package/@pb1803/preflight) · [CLI source](cli)

## Web workflow

Connect a public repository and choose 1, 3, 5 or 10 first-parent commits. Preflight fetches bounded immutable snapshots and compares each commit against its parent. The dashboard shows actual model estimates, introduced and resolved findings, current tracked issues, changed files, impact chains and an architecture derived from indexed imports, manifests and route-like decorators. Manual refresh, JSON/CSV exports and browser print/PDF are supported. The architecture studio additionally offers JSON/SVG/PNG exports, source-linked diagnostics and layered or hierarchical graph layouts. Light and dark themes are persisted locally. Asset-heavy public repositories use a bounded source-only fallback when archive downloads exceed the limit.

Current tracked issues include direct head findings and comparative regressions discovered within the selected window. Older comparative issues can be unknown; incomplete scans never prove a finding resolved. The architecture studio builds a layered source-evidenced model: frontend groups, literal HTTP requests matched to backend routes (including supported router prefixes), imported service calls in request handlers, storage/model client imports and external integration hints. React Flow provides a zoomable/pannable diagram and source evidence inspector; Radix tabs expose searchable API contracts and evidence inventory. A bounded auxiliary HTML reader does not change the ML scan scope. No extra LLM is loaded, no repository source is executed, and the result is not a runtime trace or proof of deployed services. GitHub rate limits may require browser metadata fallback; pinned pairs supplied by a client are explicitly labeled as not independently ancestry-verified. Public repositories only; no OAuth/webhook monitoring or guaranteed all-language coverage.

## CLI

Install the published package (Node >=18, Git):

```sh
npm install -g @pb1803/preflight
preflight --version
```

Alternatively, build from this repository:

```sh
git clone -b repo-intelligence https://github.com/pb1803/edi5.git
cd edi5/cli
npm test
npm pack
npm install -g ./pb1803-preflight-0.6.1.tgz
```

From your project:

```sh
preflight init --local
# OR only for authorized, non-confidential public source:
preflight init --server --send-source
git add <files>
preflight scan
preflight check
preflight hook install
```

Use `preflight scan --verbose` for full details, `--json` for machine output, `preflight init --local` to reset consent, `preflight hook uninstall` to remove our managed hook. Version 0.6.0 is published publicly as [@pb1803/preflight](https://www.npmjs.com/package/@pb1803/preflight). Server mode sends supported base/head source. For confidential projects use a trusted local backend. Exit 1 gates new high static findings; 2 means incomplete/error. ML alerts are advisory, not proof of CI failure.

## VS Code and CI/CD

Install the candidate VSIX from the [verified cross-platform release artifacts](https://github.com/pb1803/edi5/actions/runs/48740057539). Use the editor command **Preflight: Review Staged Changes (Offline)** in a trusted Git workspace. The bundled CLI works without source upload; server review requires explicit consent. [Actual editor-host verification](https://github.com/pb1803/edi5/actions/runs/48740057521). Use the [reusable CI workflow](docs/CI-INTEGRATION.md) for pull-request checks. Normal build and test jobs remain required.

## Models and evaluation

The historical dataset has 2,535 training, 561 validation and 581 test PRs. Random Forest and XGBoost structural comparators use the same seven diff features and matched training protocol. Both generate per-commit scores with rank-preserving calibration. The advisory policy considers both threshold alerts and disagreements; it does not pretend to know a winning model before CI runs. TF-IDF and fine-tuned CodeBERT form a separately calibrated 50/50 hybrid. Free Render serves CPU inference (TF-IDF primary, XGBoost and portable RF/XGB comparators). The full hybrid was trained in GPU run 20261205T115913Z-03d04b40 and verified locally; its large checkpoint is not loaded on free Render.

- [Original structural benchmark](docs/tree-benchmark.json)
- [Rank-preserving calibration follow-up](docs/research/monotonic-calibration.json)
- [GPU results](docs/research/codebert-v3-gpu.json)
- [Independent 116-PR evaluation](docs/research/external-commit-evaluation.json)
- [Training parameters and ensemble weights](docs/research/model-selection.json)
- [Independent AI/Web3 evaluation](docs/research/domain-external-evaluation.json)
- [Domain-adapted RF/XGB candidate evaluation](docs/research/domain-candidate-evaluation.json)
- [Expanded corpus evaluation](docs/research/expansion-v2-evaluation.json) — 1,048 development records; 246 independent holdout records; research-only, not promoted
- [Frozen external hybrid procedure](docs/EXTERNAL-HYBRID.md) and [completed results](docs/research/external-hybrid-evaluation.md)
- [Final verification checklist](docs/FINAL-VERIFICATION.md)

Independent evaluation detected only 2 of 12 failures with RF and 3 of 12 with XGB. Always-pass accuracy is 89.7%; accuracy alone is misleading. Neither structural model is a reliable standalone CI gate. No claim that risk estimates are guarantees. Model input is a diff, not an entire repository trained representation; repository intelligence is deterministic analysis. The underlying CI labels may include infrastructure failures.

## Run locally

```sh
python -m venv .venv
# Activate your environment, then:
pip install -r requirements.txt
python -m pytest -q
cd frontend
npm install
npm run build
cd ..
# set PREFLIGHT_ARTIFACT_DIR to the absolute demo-models directory
uvicorn api.main:app --host 127.0.0.1 --port 8000
```

For full hybrid inference use the trusted complete matching training-run artifacts and `python -m scripts.serve_v3 --artifacts /path/to/models` after installing `requirements-model.txt`. The Dockerfile builds the production frontend and serves it from FastAPI. See [original documentation](README-v1.md) and [release verification](docs/FINAL-VERIFICATION.md).

## Safety and limitations

Read-only, bounded, supported text files only. Static findings are evidence to review, not proof of exploitability or CI failure. No private code or credentials should be uploaded to the unauthenticated academic deployment. No secrets in source, no executing user code. Public service has quotas and cold starts. Full production authentication, continuous monitoring, repository-scale training and stronger external recall remain extensions.

## Scan job workflow

The browser submits bounded public history jobs through `/api/repository/jobs` and polls real metadata, snapshot, analysis and architecture stages. A single worker and three outstanding jobs limit resource use. Completed public analysis reports are stored in SQLite (not raw source), expire after 24 hours and are bounded to 24 retained records. Set `PREFLIGHT_SCAN_DB` to a persistent local path for durable self-hosting; free Render's filesystem is ephemeral. Browser recent scans store report identifiers only. Immutable verified SHA scans can reuse a matching release result; mutable refs and client-pinned pairs are refreshed. This is not a multi-user account database or continuous monitoring.

[GitHub Actions integration](docs/CI-INTEGRATION.md).

The new [AI/Web3 independent evaluation](docs/research/domain-external-evaluation.json) contains 120 naturally occurring exact-head PR outcomes from six projects, 15 failures. Frozen TF-IDF detects 4/15 failures, RF and XGB 1/15 each. Neither tree model is suitable as a standalone gate. The developer review studio exposes actual selected-commit model evidence, read-only source diff and optional exact-head CI outcomes.
