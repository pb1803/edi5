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
Publish only from an authenticated authorized npm account. The public registry returned 404 for preflight-ci-pb1803 during the release check; availability is not a reservation. Verify the name again before publishing, run the tests, inspect the pack contents and run `npm publish --access public`. Do not share an npm credential. If scope ownership is absent, choose an available package name under the publisher's account and update all package/docs/test references before release.

## Outstanding product boundaries
No claim of automatic future-push monitoring, GitHub OAuth, per-commit ground-truth model routing, full hybrid on Render, or complete repository coverage outside supported limits. Record real team contributions via meaningful commits and pull requests.
