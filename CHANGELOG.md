# Changelog

## 0.1.0

Initial release for Python 3.11 and later.

- Compare source files, Python source roots and wheels without importing the inspected packages.
- Show a minimum-argument example for rejected calls and flag possible silent argument movement.
- Locate affected calls through imported names, aliases, directly constructed instances and single-base `super()` calls.
- Generate terminal, JSON, Markdown and self-contained HTML reports. Run as a composite GitHub Action with selectable failure policies.
- Reproduce the [HTTPX and Starlette compatibility case](docs/httpx-starlette.md) using verified wheels.

The first release focuses on ordinary Python declarations. Native extensions, dynamic dispatch and behavioral changes require separate tests. See the [limits](docs/algorithm.md#limits).
