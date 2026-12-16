"""Reproduce the HTTPX / Starlette example using four hash-pinned wheels."""

from __future__ import annotations

import argparse
import hashlib
import urllib.request
from pathlib import Path

from callrift import compare
from callrift.render import render

# PyPI file URLs and SHA-256 digests. Never install or import these wheels.
WHEELS = {
    "httpx-0.27.2": (
        "56/95/9377bcb415797e44274b51d46e3249eba641711cf3348050f76ee7b15ffc",
        "7bb2708e112d8fdd7829cd4243970f0c223274051cb35ee80c03301ee29a3df0",
    ),
    "httpx-0.28.0": (
        "8f/fb/a19866137577ba60c6d8b69498dc36be479b13ba454f691348ddf428f185",
        "dc0b419a0cfeb6e8b34e85167c0da2671206f5095f1baa9663d23bcfd6b535fc",
    ),
    "starlette-0.36.3": (
        "eb/f7/372e3953b6e6fbfe0b70a1bb52612eae16e943f4288516480860fcd4ac41",
        "13d429aa93a61dc40bf503e8c801db1f1bca3dc706b10ef2434a36123568f044",
    ),
    "starlette-0.37.2": (
        "fd/18/31fa32ed6c68ba66220204ef0be798c349d0a20c1901f9d4a794e08c76d8",
        "6fe59f29268538e5d0d182f2791a479a0c64638e6935d1c6989e63fb2699c6ee",
    ),
}


def fetch(folder: Path, name: str, *, offline: bool) -> Path:
    slug, expected = WHEELS[name]
    path = folder / f"{name}-py3-none-any.whl"
    if path.is_file():
        data = path.read_bytes()
    else:
        if offline:
            raise SystemExit(f"Missing {path} in offline mode")
        url = f"https://files.pythonhosted.org/packages/{slug}/{path.name}"
        with urllib.request.urlopen(url, timeout=30) as response:
            data = response.read(2_000_000)
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit(f"SHA-256 mismatch for {path}")
    if not path.exists():
        path.write_bytes(data)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("reports"))
    parser.add_argument("--offline", action="store_true", help="require cached wheels")
    args = parser.parse_args()
    cache = args.out / "wheels"
    cache.mkdir(parents=True, exist_ok=True)
    paths = {key: fetch(cache, key, offline=args.offline) for key in WHEELS}
    for version in ("0.36.3", "0.37.2"):
        key = f"starlette-{version}"
        report = compare(paths["httpx-0.27.2"], paths["httpx-0.28.0"], consumer=paths[key])
        for fmt in ("json", "html"):
            (args.out / f"{key}.{fmt}").write_text(render(report, fmt) + "\n", encoding="utf-8")
        hits = [
            (finding.symbol, site.location, site.reason)
            for finding in report.findings
            for site in finding.sites
        ]
        expected = (
            [("httpx.Client", "starlette/testclient.py:429", "unexpected keyword 'app'")]
            if version == "0.36.3"
            else []
        )
        if hits != expected or (report.checked_calls, report.skipped_calls) != (10, 2):
            raise SystemExit(f"Unexpected report for {key}. Inspect the files in {args.out}")
        print(
            f"{key} · {report.checked_calls} checked · {report.skipped_calls} skipped · {len(hits)} affected"
        )
        for symbol, location, reason in hits:
            print(f"  {location} · {symbol} · {reason}")


if __name__ == "__main__":
    main()
