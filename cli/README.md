# Preflight CLI (0.6.1 development candidate)

Node.js >=18 and Git. Install the [public npm package](https://www.npmjs.com/package/@pb1803/preflight): `npm install -g @pb1803/preflight`. Verify with `preflight --version`. Alternatively, run `npm pack` then `npm install -g ./pb1803-preflight-0.6.1.tgz` from this directory.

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

Exact unique content renames preserve existing direct findings. Git numstat recognizes exact renames. Frozen ML models continue to use the original reconstructed snapshot diff for comparability; their scores may still reflect rename churn.

Development candidate adds `preflight doctor` (no source upload), explicit missing-parent errors, and a conservative possible-credential precheck before sending to the public academic server. This heuristic is not comprehensive secret detection. Review authorization and source contents independently.
