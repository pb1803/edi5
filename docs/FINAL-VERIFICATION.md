# Final product verification checklist

The release uses the isolated repo-intelligence branch and the existing free Render service. The previous main branch remains unchanged pending a reviewed integration PR.

## Repeatable workflows
- `npm test` in cli verifies staged index behavior, report output, consent and managed hook safeguards.
- `python -m pytest -q` verifies the repository engine, model calibration, history lifecycle and architecture extraction.
- `npm run build` in frontend verifies TypeScript and production bundling.
- Docker smoke workflow checks the real packaged CPU model inference and repository comparisons.
- Final product release workflow checks real public history, a deliberate cross-file refactor regression in a disposable clone, and the npm tarball.
- Existing external evaluation: https://github.com/pb1803/edi5/actions/runs/47549220296

## Manual demonstration
Open the Render application, connect `pb1803/PDF_RAG`, select 5 commits and inspect the per-commit comparison. The latest environment-template-only commit may not have a model score (unsupported file); do not represent it as zero. Open current and resolved findings, inspect architecture and export the report. TestPilot-QA is another example; many of its latest commits only rename screenshots so select a meaningful code commit if comparing ML.

In a disposable clone of TestPilot-QA, rename `generate_test_cases` in `backend/test_generator.py` without updating the import in `backend/main.py`. Stage it and use the configured CLI. Expected cross-file finding: removed-imported-symbol at the importer. Correct the importer and call before committing. Do not push deliberately broken source. The test is a deliberate regression, not evidence of naturally observed CI failure.

## npm release
Version 0.6.0 of `@pb1803/preflight` is publicly published and installation from npm was verified on Windows. Source version 0.6.1 is a development candidate; publish only after verification from an authorized account. Never overwrite an existing npm version. See [CI integration](CI-INTEGRATION.md).

## Outstanding product boundaries
No claim of automatic future-push monitoring, GitHub OAuth, per-commit ground-truth model routing, full hybrid on Render, or complete repository coverage outside supported limits. Record real team contributions via meaningful commits and pull requests.


## Domain-adapted model experiment (11 December 2026)

Successful run: https://github.com/pb1803/edi5/actions/runs/48723748820 . The complete measured summary is in [domain-candidate-evaluation.json](research/domain-candidate-evaluation.json). 593 development PRs from 19 repositories; 116 held-out PRs from three disjoint repositories, including 38 failures. RF selected on development average precision. Both candidates detect 34/38 failures, versus 4/38 for each frozen comparator. False-positive rates of 65.4% and 71.8% remain unacceptable for a standalone gate. Web3 holdout has only three failures. No production model changes; no external hybrid result is claimed. Candidate weights are workflow artifacts, not a published production release.


## Expanded data and editor release (11 December 2026)

- Initial expansion run: https://github.com/pb1803/edi5/actions/runs/48725113540 ; 265 numeric rows preserved before the installation API quota was exhausted; no fresh holdout, no training result. Resume plan is committed in research/expansion-v2-plan.json; resume workflow: https://github.com/pb1803/edi5/actions/runs/48726058881 .
- Cross-platform CLI and extension integration tests succeeded on Windows, macOS and Linux: https://github.com/pb1803/edi5/actions/runs/48725493884 . CLI 0.6.1 tarballs and the Linux-built 0.2.0 VSIX are artifacts. This validates packaging and bundled CLI integration. The subsequent actual VS Code extension host also passed: https://github.com/pb1803/edi5/actions/runs/48726602324 . No new npm publication claimed.
- Candidate browser test and Docker smoke passed for 06d046e: https://github.com/pb1803/edi5/actions/runs/48725493795 and https://github.com/pb1803/edi5/actions/runs/48725493769 .
- The external frozen hybrid evaluator is implemented; see [external hybrid procedure](EXTERNAL-HYBRID.md). The checkpoint remains private and requires a network-enabled local/GPU runtime; the completed independent GPU evaluation is recorded in [external-hybrid-evaluation.md](research/external-hybrid-evaluation.md). No production promotion.

- Latest cross-platform rerun: https://github.com/pb1803/edi5/actions/runs/48726602397 . The final browser candidate adds search, review-status filter and hash navigation. The candidate Docker smoke passed: https://github.com/pb1803/edi5/actions/runs/48726473582 .

## Release handover

Download the tested tarball and VSIX from the latest successful cross-platform workflow, not an arbitrary older package. Publish 0.6.1 from an authenticated npm owner account only after checking the version is unused and verifying the artifact. The academic web service is updated separately on Render; private GPU weights are never included in the image. Dataset expansion is an isolated research workflow and must not block normal product tests or auto-promote weights.


## Integrated academic release — 11 December 2026

All three team contributions have been merged with original authorship preserved: [CLI PR #2](https://github.com/pb1803/edi5/pull/2), [architecture PR #3](https://github.com/pb1803/edi5/pull/3), [UI PR #4](https://github.com/pb1803/edi5/pull/4). The reviewed integrated UI commit is `0273baa14918bcefd3eada461f2cdad63a1e0721`. Candidate checks passed: 103 Python tests (one skipped), 17 CLI tests, frontend build, checkpoint validation, [production Docker smoke](https://github.com/pb1803/edi5/actions/runs/48769388786), [browser regression](https://github.com/pb1803/edi5/actions/runs/48769388821) including theme persistence, actual API analysis, consent and architecture exports. The latest verified CLI package and editor artifacts remain [release matrix 48740057539](https://github.com/pb1803/edi5/actions/runs/48740057539); actual editor-host test [48740057521](https://github.com/pb1803/edi5/actions/runs/48740057521).

The frozen external hybrid test scored all 246 independent PR changes (37 observed failures); hybrid found 1/37 at its frozen threshold. No model promotion or score manipulation. Expanded structural candidates are research-only. The platform is UnifyCI and its npm/VS Code tool is Preflight. npm 0.6.1 publication requires the authenticated package owner; do not claim publication before verification. The default main branch is intentionally preserved; the release branch is repo-intelligence.
