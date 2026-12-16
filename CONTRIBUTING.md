# Contributing to Callrift

Reports and pull requests are welcome in English or Portuguese. Você pode abrir uma issue em português.

## Reproduce a problem

The most useful report has a baseline, a candidate and a single call. Include the Python version, `callrift --version`, the command and the result you expected. Replace application data, tokens and private names with a minimal example.

For a wrong result, distinguish the three stages.

1. Is the public name present in the report’s scope? Look at re-exports and decorators.
2. Does the example really bind to the old signature and fail on the new one?
3. Does the consumer call refer to that object? Check aliases and local shadowing.

For sensitive findings, use the [security policy](SECURITY.md).

## Local development

Create and activate a virtual environment with Python 3.11 or newer. From the root, run the following commands.

```sh
python -m pip install -e '.[dev]'
python -m pytest --cov=callrift --cov-fail-under=90
ruff check .
ruff format --check .
mypy src
python -m callrift examples/before examples/after --consumer examples/consumer --fail-on never
```

The test suite runs offline after installation. The optional [HTTPX case](docs/httpx-starlette.md) has a separate command because its first run downloads four pinned wheels. CI checks the installed distribution and runs the example Action too. On pushes to main and pull requests, the baseline Action also compares the public `callrift.compare` signature against the proposed version.

## Make a focused change

- Add a failing regression test with a minimal fixture. For solver changes also exercise `tests/test_binding.py` against the interpreter.
- Keep the analyzer independent of network access and package imports. Use the standard library at runtime.
- Preserve deterministic ordering in reports. Document additions to the JSON contract and provide a migration path for incompatible schema changes.
- Include before and after output for user-facing changes. Update the Portuguese quick start when commands change.

Describe the problem, approach, test results and remaining uncertainty in the pull request. Maintainers review changes and decide when to release them.
