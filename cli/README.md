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
preflight scan --verbose
preflight scan --json
preflight scan --output review.json
preflight scan --staged-summary
preflight check
preflight doctor
preflight status
preflight hook install
```

Consent is stored in the local Git config (not tracked files). Server mode sends bounded base/head source; do not send secrets or private code to the public academic service. `preflight init --local` resets to offline. `preflight scan --local` overrides for one scan. `preflight status` shows settings. `--verbose` expands model scores; `--json` outputs JSON; `--output PATH` saves the same complete JSON report and refuses to overwrite an existing path unless `--overwrite` is also given. Export confirmation goes to stderr, so `--json --output PATH` keeps stdout machine-readable. `--staged-summary` lists staged paths and line counts only; it does not send source or use the configured server. It is informational only and cannot be combined with `check`, `--fail-on-high`, `--json` or `--verbose`. `--plain` disables terminal color (the `NO_COLOR` convention is also honored). `--head REF --base REF` compares committed changes. `--diff-only` sends the actual Git patch, without a repository graph. Explicit `--api URL --send-source` works without saving settings.

Optional hook refuses existing hooks/custom hooks paths; uninstall removes only managed content. `preflight check` gates new high static findings, not ML alerts alone. Exit 0 means completed without the selected gate; 1 high finding; 2 incomplete or error. No code execution, no guarantee of CI pass. Offline mode lacks trained models and full AST analysis.

Exact unique content renames preserve existing direct findings. Git numstat recognizes exact renames. Frozen ML models continue to use the original reconstructed snapshot diff for comparability; their scores may still reflect rename churn.

Development candidate adds `preflight doctor` (no source upload), explicit missing-parent errors, and a conservative possible-credential precheck before sending to the public academic server. This heuristic is not comprehensive secret detection. Review authorization and source contents independently.

`preflight doctor` checks Git, the Node.js requirement and, if configured, the backend health endpoint. It does not upload source. For `Git is not installed`, install Git and make sure it is on `PATH`. For an unsupported Node version, install Node.js 18 or newer. For a backend health/network error, check the configured URL, connectivity and service health; offline checks continue with `preflight init --local`. Invalid or unavailable `--head`/`--base` references suggest fetching the needed history or correcting the reference. Empty initial repositories are supported; run `git add` before scanning to review staged work.

## Disposable high-risk and corrected-change demo

This shell example creates and deletes only a temporary repository. It uses the built-in offline rule for `os.system(...)`, and never changes a real project's production files:

```sh
demo=$(mktemp -d)
cd "$demo"
git init -q
git config user.name Demo
git config user.email demo@example.invalid
printf 'import os\nos.system(user_input)\n' > app.py
git add app.py
preflight scan
# Expected: a new MEDIUM suspicious-execution finding at app.py:2.
git commit -m 'add example risky code'
printf 'import subprocess\nsubprocess.run(["echo", "safe"], check=True)\n' > app.py
git add app.py
preflight scan
# Expected: the finding is resolved; no introduced static finding remains.
cd /
rm -rf "$demo"
```

The report separates overall review risk from model failure probability. Offline mode has no trained-model probability; it is shown as unavailable, never as zero. Static high findings are gateable through `preflight check`; experimental ML and Random Forest/XGBoost advisory scores do not block commits by themselves.
