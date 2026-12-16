# Security policy

## Reporting a concern

Use GitHub’s **Report a vulnerability** option under [Security](https://github.com/p67773268-bit/callrift/security) when available. If private reporting is unavailable, open an issue asking the maintainer for a private contact channel. Keep sensitive material and reproduction details out of public issues.

Please include the Callrift and Python versions, affected input type, expected behavior and impact in a private report. Use a minimal sanitized fixture. Remove credentials and private source.

## Handling inputs

Callrift reads Python syntax and wheel members without importing the analyzed project, evaluating default expressions, extracting archives or running package build scripts. The command itself makes no network requests. The separate reproduction script downloads four pinned wheels only when they are missing.

Parsing and archive processing consume resources. Limits are documented in [the analysis guide](docs/algorithm.md#limits). Run analysis of untrusted inputs on an isolated worker with resource limits, no secrets and read-only permissions. Use a trusted copy of Callrift and a trusted output path. Review reports before sharing them. They include input filenames, public identifiers, argument names and source locations.

Keep pull request workflows on the `pull_request` event with minimal permissions. The example in [the Actions guide](docs/actions.md) checks out both versions as data.
