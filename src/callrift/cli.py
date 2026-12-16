"""Command line entry point."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import InputError, __version__, compare
from .render import render


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="callrift",
        description="Show Python calls that a new version can no longer accept.",
        epilog="Exit codes: 0 passed, 1 policy failed, 2 input or usage error.",
    )
    cli.add_argument("before", type=Path, help="baseline .py file, source root or .whl")
    cli.add_argument("after", type=Path, help="candidate .py file, source root or .whl")
    cli.add_argument(
        "--consumer", type=Path, help="look for impacted calls in this source root, file or wheel"
    )
    cli.add_argument(
        "--scope",
        default="*",
        metavar="GLOB",
        help="filter dotted public names, e.g. 'httpx.Client*'",
    )
    cli.add_argument("-f", "--format", choices=("text", "json", "markdown", "html"), default="text")
    cli.add_argument("-o", "--output", type=Path, help="write UTF-8 report here instead of stdout")
    cli.add_argument(
        "--fail-on",
        choices=("breaking", "review", "affected", "never"),
        default="breaking",
        help="default: breaking. 'review' includes both levels. 'affected' requires --consumer",
    )
    cli.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return cli


def main(argv: list[str] | None = None) -> int:
    cli = parser()
    args = cli.parse_args(argv)
    if args.fail_on == "affected" and not args.consumer:
        cli.error("--fail-on affected requires --consumer")
    try:
        if (
            args.output
            and args.output.exists()
            and any(
                p and p.exists() and args.output.samefile(p)
                for p in (args.before, args.after, args.consumer)
            )
        ):
            raise InputError("output would overwrite an input")
        report = compare(args.before, args.after, consumer=args.consumer, scope=args.scope)
        text = render(report, args.format)
        if args.output:
            args.output.write_text(text.rstrip() + "\n", encoding="utf-8")
        else:
            print(text.rstrip())
        return int(report.fails(args.fail_on))
    except (InputError, OSError, RecursionError) as exc:
        print(f"callrift: {exc}", file=sys.stderr)
        return 2
