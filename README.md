# Callrift

[![Checks](https://github.com/p67773268-bit/callrift/actions/workflows/checks.yml/badge.svg)](https://github.com/p67773268-bit/callrift/actions/workflows/checks.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-126861)](pyproject.toml)
[![MIT license](https://img.shields.io/badge/license-MIT-314859)](LICENSE)
[Português](docs/pt-BR.md) · [How it works](docs/algorithm.md) · [GitHub Actions](docs/actions.md)

**Which Python calls will break if I ship this release?** Callrift compares two versions of a library, constructs a small call the new signature rejects, and finds affected lines in downstream code.

It reads `.py` files, source trees and wheels locally. It never installs or imports the packages being compared. The CLI has no runtime dependencies.

## A real upgrade, one affected line

HTTPX 0.28.0 removed the `app` argument from `Client`. Callrift follows a single-base `super().__init__` call in Starlette 0.36.3 back to that constructor.

```text
httpx.Client(app=...)  →  unexpected keyword 'app'
starlette/testclient.py:429
```

Holding the HTTPX versions fixed and switching the consumer to Starlette 0.37.2 removes this finding. [Reproduce the comparison](docs/httpx-starlette.md) with four hash-pinned PyPI wheels.

![Callrift report with 135 HTTPX signatures analyzed, 13 breaking changes and one affected call in Starlette](docs/httpx-report.png)

## Try it in a minute

Use Python 3.11 or newer. [Download the wheel](https://github.com/p67773268-bit/callrift/releases/latest) for the CLI, or clone the repository to try the examples. Run these commands in a virtual environment.

```sh
git clone https://github.com/p67773268-bit/callrift.git
cd callrift
python -m pip install .
callrift examples/before examples/after --consumer examples/consumer --fail-on never
```

The [example](examples) includes a removed keyword, a positional swap and a removed function. Only two appear in the checkout code.

| Public callable | Example | Result in the consumer |
| --- | --- | --- |
| `parcel.dispatch` | `dispatch(..., express=...)` | Rejected at `checkout.py:6` |
| `parcel.route` | `route(..., ...)` | Values change destinations at `checkout.py:7` |
| `parcel.track` | `track(...)` | Removed, no resolved calls |
| `parcel.label` | `label(...)` | Still accepted |

The ellipses stand for arbitrary values. Callrift checks how arguments bind to parameters. A change to the meaning of a value requires a behavior test.

### Review a release candidate

```sh
callrift old/dist/library-1.0-py3-none-any.whl new/src \
  --consumer downstream/src --format html --output report.html
```

Use matching import roots, such as two `src/` directories or two directories named `library/`. Quote `--scope 'library.Client*'` to narrow the public names. Open the resulting file locally to search, filter or print the report.

| Option | Effect |
| --- | --- |
| `--format text` | Terminal output, the default |
| `--format markdown` | GitHub job summary or review notes |
| `--format json` | Versioned report for automation |
| `--format html` | Standalone report with no external assets |
| `--fail-on breaking` | Fail on rejected calls, removed callables or sync/async changes. Default |
| `--fail-on review` | Also fail on potential rebinding or uncertain resolution |
| `--fail-on affected` | Fail only on findings with matched downstream calls. Requires `--consumer` |
| `--fail-on never` | Show findings without failing the check |

Exit status `0` means the selected policy passed, `1` means findings triggered it, and `2` indicates an input or usage error. A failing policy still writes its report.

### Use the Python API

```python
from callrift import compare

report = compare("examples/before", "examples/after", consumer="examples/consumer")
for finding in report.findings:
    for site in finding.sites:
        print(site.location, site.call, site.reason)
```

See [report fields](docs/algorithm.md#reading-a-report) or [add a check to pull requests](docs/actions.md).

## What it can establish

- For ordinary Python signatures, Callrift tests positional-only, positional-or-keyword, keyword-only, variadic and required arguments. It produces a minimum-argument example when a previously valid call becomes invalid.
- The source reader handles explicit constructors, directly defined methods, package re-exports, in-tree wildcard imports and literal `__all__` lists. The consumer pass handles imported aliases, immediate constructor calls and single-base `super()`.
- Changed parameter destinations deserve review. A different name, a new decorator or a missing static definition can have a benign explanation.
- Native extensions, generated APIs, runtime decorators, arbitrary inheritance, changes to defaults or return values, and dynamic dispatch need additional checks. A clean report covers the signatures and calls it could resolve. [Read the limits](docs/algorithm.md#limits) before making it a release requirement.

## Contribute

A small example of a wrong or missing finding is particularly useful. [Report a problem](https://github.com/p67773268-bit/callrift/issues/new/choose), read the [contributing guide](CONTRIBUTING.md), or review the [security policy](SECURITY.md).

[Changelog](CHANGELOG.md) · [Release checklist](docs/releases.md) · [MIT license](LICENSE)
