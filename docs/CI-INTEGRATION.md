# GitHub Actions integration

Use the reusable workflow from a trusted, reviewed immutable commit of this repository. It reads Git objects with a pinned published Preflight CLI, does not execute PR source, and uploads a JSON analysis artifact. Normal test/build jobs are still required. The caller controls whether new high static findings gate the job; incomplete scans fail distinctly. ML alerts never act as a sole gate.

Example caller (replace the workflow ref with the verified release commit):

```yaml
name: Preflight review
on:
  pull_request:
    types: [opened, synchronize, reopened]
permissions:
  contents: read
jobs:
  preflight:
    if: github.event.pull_request.head.repo.full_name == github.repository
    uses: pb1803/edi5/.github/workflows/preflight-public-review.yml@repo-intelligence
    with:
      base_sha: ${{ github.event.pull_request.base.sha }}
      head_sha: ${{ github.event.pull_request.head.sha }}
      send_public_source: false
      block_high: true
```

The default offline mode does not run trained models or comprehensive AST checks. Enable `send_public_source: true` only for public, non-confidential source authorized for the academic service. Never use the public endpoint for private code, credentials or secrets. Remote mode is bounded and can fail if the service is busy or scope exceeds limits. Same-repository PRs only in this example; no elevated fork token or pull_request_target is required.

CI outcome studies exclude Preflight's own review job to avoid using model predictions as ground truth.
