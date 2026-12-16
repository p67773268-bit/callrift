# When an HTTPX upgrade breaks a Starlette test client

A maintainer reviewing an HTTPX upgrade can check the consumer before changing its environment. This case fixes the library pair at HTTPX 0.27.2 → 0.28.0 and varies one input, the Starlette wheel.

## Reproduce

Run from the repository root in a virtual environment.

```sh
python -m pip install .
python scripts/reproduce.py
python scripts/reproduce.py --offline
```

The [script](../scripts/reproduce.py) downloads four wheels from `files.pythonhosted.org`, verifies their SHA-256 digests, and reads their Python members in memory. The script checks cached files again on each run. It writes both HTML and JSON for each Starlette version under `reports/` and exits with an error if the expected sites or coverage counts change.

For a narrower terminal view, run the following command after the first download.

```sh
callrift reports/wheels/httpx-0.27.2-py3-none-any.whl \
  reports/wheels/httpx-0.28.0-py3-none-any.whl \
  --consumer reports/wheels/starlette-0.36.3-py3-none-any.whl \
  --scope httpx.Client --fail-on never
```

## Results

The unfiltered comparison resolved 135 public HTTPX callables in the baseline. It identified 13 callables for which an accepted call becomes invalid. The downstream pass answers a narrower question.

| Starlette | Resolved calls checked | Skipped | Affected | Location |
| --- | ---: | ---: | ---: | --- |
| 0.36.3 | 10 | 2 | 1 | `starlette/testclient.py:429` |
| 0.37.2 | 10 | 2 | 0 | — |

1. The [HTTPX release notes](https://github.com/encode/httpx/releases/tag/0.28.0) document removal of the deprecated `app` argument.
2. [Starlette 0.36.3](https://github.com/Kludex/starlette/blob/0.36.3/starlette/testclient.py#L429-L436) passes `app` through `super().__init__`. The scanner follows the single base `httpx.Client`. Its smallest rejected example is `httpx.Client(app=...)`.
3. [Starlette 0.37.2](https://github.com/Kludex/starlette/blob/0.37.2/starlette/testclient.py#L455-L461) passes the transport without that keyword. The [Starlette release notes](https://github.com/Kludex/starlette/releases/tag/0.37.2) describe the change.

The counts include only calls the scanner could associate with analyzed names. Calls with argument unpacking or an invalid baseline binding are skipped. The script never starts a server or runs either project’s tests. These measurements describe a historical compatibility case and do not imply that either project uses Callrift.
