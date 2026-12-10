# Preflight CLI

A dependency-free Node.js CLI for inspecting **staged Git changes**, not your unstaged working tree. The default mode is local, read-only and never uploads code. It uses lightweight suspicious-code checks and relative JS/TS import paths; it does not claim to predict CI failure without a trained backend.

```sh
# From the project source, create an installable npm tarball.
cd cli
npm test
npm pack
npm install -g ./preflight-ci-cli-0.5.0.tgz
# From a Git repository:
preflight scan
preflight scan --json
preflight scan --fail-on-high
preflight scan --head HEAD --base HEAD~1
```

For AST-based Python repository analysis, transitive dependency analysis and an existing calibrated **diff-only** predictor, explicitly opt into a trusted server:

```sh
preflight scan --api https://preflight-repository-intelligence.onrender.com --send-source
```

Server mode sends bounded base/head snapshots (source code) to the URL. Never send private, confidential or secret-bearing code to the public academic demo. Use your own local server if needed. The scanner does not execute source files, install dependencies or modify Git hooks. It skips generated/vendor files, symlinks, submodules, binary files and oversized entries; coverage is displayed. An incomplete scan exits 2. Exit 1 with `--fail-on-high` means a new high-severity finding; 0 means scan completed, not guaranteed CI success. Node >=18 and Git are required. The package is installable from the tarball; public npm registry publication is a separate authenticated step.

For a large repository, the optional `--diff-only` mode sends only the actual Git patch and skips dependency graph analysis. It includes additions and deletions, and excludes unstaged edits. The same calibrated prediction API is used.

```sh
preflight scan --api https://preflight-repository-intelligence.onrender.com --send-source --diff-only
```

Use only non-confidential source with the public service. Local-only scanning remains the default. For private source, run the backend locally. `--fail-on-high` is an explicit static finding gate, not a guarantee that CI will succeed.

## Reading the report

The terminal report shows the actual Git file and line counts, indexed supported-file coverage, calibrated CI failure estimate and threshold, numbered new findings (file, line where available, rule, reason, fix), and potential downstream impacts. ANSI colors are only used on interactive terminals; set NO_COLOR to disable. JSON output preserves the machine-readable report and adds a changes object. Offline mode cannot estimate CI failure probability. HIGH means a high-severity static finding, MEDIUM means review evidence, LOW means no blocking evidence in the analyzed scope, and UNKNOWN means incomplete or unavailable evidence. Diff-only does not compile full source files. The explicit --fail-on-high gate remains static-only and is not an ML guarantee.
