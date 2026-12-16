# Check a pull request

Callrift runs as a composite GitHub Action. It uses the runner’s Python 3.11+ and Bash. It needs no token, API key, package installation or write permission. Findings appear in the job summary.

This example checks two source roots in a repository that keeps Python packages under `src/`. The baseline is the exact base commit of the pull request. The candidate is the proposed head commit. Use a reviewed full commit SHA for the Callrift action when pinning dependencies in production.

```yaml
name: Public API
on: pull_request

permissions:
  contents: read

jobs:
  compare:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ github.event.pull_request.base.sha }}
          path: baseline
          persist-credentials: false
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ github.event.pull_request.head.sha }}
          path: candidate
          persist-credentials: false
      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
        with:
          python-version: "3.13"
      - uses: p67773268-bit/callrift@v0.1.0
        with:
          before: baseline/src
          after: candidate/src
          fail-on: breaking
```

## Choose a policy

- Start with `fail-on: never` to collect feedback. Input errors still fail the job.
- For a library release, use `breaking` or `review`. The second includes possible argument rebinding and unresolved signatures.
- To check usage in your own examples, add `consumer: baseline/examples` and `fail-on: affected`. Confirm that the report lists resolved calls. A count of zero can indicate that your imports are outside the scanner’s model.
- For a single namespace, set `scope: 'library.api.*'`. The star also matches dots.

## Review the evidence

Look first at the example call and the two declarations. Confirm matched sites against the actual code, especially imports and inherited methods. For an intentional breaking change, include migration instructions and run the downstream tests. See the [workflow that exercises this action](../.github/workflows/checks.yml).

For large reports, use the [CLI](../README.md) to produce JSON or HTML and upload a job artifact. GitHub limits the size of a step summary. Treat file names, parameter names and line numbers as source metadata when deciding who can access it.
