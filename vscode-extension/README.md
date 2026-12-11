# Preflight VS Code extension

Install a verified `.vsix` from the GitHub Actions release artifact (Extensions → Install from VSIX). Node.js 18+ and Git must be available on PATH. Open a trusted Git workspace.

- **Preflight: Review Staged Changes (Offline)** uses the bundled CLI and actual Git index; no source upload. Reports are shown in a new JSON editor. Exit status distinguishes high findings from incomplete analysis.
- **Preflight: Review Staged Changes (Server)** asks before each upload, using the configured endpoint; only authorized non-confidential code. The CLI blocks suspected credentials for the public academic endpoint. ML scores are advisory.
- **Preflight: Scan Active File** provides existing diagnostics and suggestions. Automatic active-file scanning is limited to loopback backends and is off by default. Remote manual scans require confirmation.

Build from the monorepo with `npm install && npm test` in this directory. The build copies the exact CLI source into the extension. No Marketplace publication or guaranteed CI success is claimed.
