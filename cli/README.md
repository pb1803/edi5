# Preflight CLI

A dependency-free Node.js CLI for inspecting **staged Git changes**, not your unstaged working tree. The default mode is local, read-only and never uploads code. It uses lightweight suspicious-code checks and relative JS/TS import paths; it does not claim to predict CI failure without a trained backend.

```sh
# From the project source, create an installable npm tarball.
cd cli
npm test
npm pack
npm install -g ./preflight-ci-cli-0.4.0.tgz
# From a Git repository:
preflight scan
preflight scan --json
preflight scan --fail-on-high
preflight scan --head HEAD --base HEAD~1
```

For AST-based Python repository analysis, transitive dependency analysis and an existing calibrated **diff-only** predictor, explicitly opt into a trusted server:

```sh
preflight scan --api https://YOUR-VERIFIED-PREFLIGHT-HOST --send-source
```

Server mode sends bounded base/head snapshots (source code) to the URL. Never send private, confidential or secret-bearing code to the public academic demo. Use your own local server if needed. The scanner does not execute source files, install dependencies or modify Git hooks. It skips generated/vendor files, symlinks, submodules, binary files and oversized entries; coverage is displayed. An incomplete scan exits 2. Exit 1 with `--fail-on-high` means a new high-severity finding; 0 means scan completed, not guaranteed CI success. Node >=18 and Git are required. The package is installable from the tarball; public npm registry publication is a separate authenticated step.
