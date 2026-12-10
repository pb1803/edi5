# Preflight CLI 0.6.0

Node.js >=18 and Git. Install a tested tarball: `npm pack` then `npm install -g ./preflight-ci-pb1803-0.6.0.tgz` from this directory. Planned registry package: preflight-ci-pb1803. Registry release requires an authorized npm publisher. After publication, use npm install -g preflight-ci-pb1803.

In your own Git repository:

```sh
preflight init --local
# OR for authorized public source only:
preflight init --server --send-source
# OR private trusted local server:
preflight init --api http://localhost:8000 --send-source
git add <files>
preflight scan
preflight check
preflight hook install
```

Consent is stored in the local Git config (not tracked files). Server mode sends bounded base/head source; do not send secrets or private code to the public academic service. `preflight init --local` resets to offline. `preflight scan --local` overrides for one scan. `preflight status` shows settings. `--verbose` expands model scores; `--json` outputs JSON. `--head REF --base REF` compares committed changes. `--diff-only` sends the actual Git patch, without a repository graph. Explicit `--api URL --send-source` works without saving settings.

Optional hook refuses existing hooks/custom hooks paths; uninstall removes only managed content. `preflight check` gates new high static findings, not ML alerts alone. Exit 0 means completed without the selected gate; 1 high finding; 2 incomplete or error. No code execution, no guarantee of CI pass. Offline mode lacks trained models and full AST analysis.
