"""Render a report without copying argument values or loading remote assets."""

from __future__ import annotations

import json
import re
from html import escape
from importlib.resources import files

from .analysis import Finding, Report


def _safe(s: str) -> str:
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", "?", s)


def _summary(r: Report) -> str:
    counts = (
        f"{r.analyzed} analyzed · {r.breaking} breaking · {len(r.findings) - r.breaking} for review"
    )
    return counts if r.consumer is None else f"{counts} · {r.affected} affected calls"


def _coverage(r: Report) -> str:
    return (
        f"{r.checked_calls} resolved calls checked, {r.skipped_calls} skipped "
        "(unpacked or invalid on baseline)"
    )


def _plain(r: Report, markdown: bool) -> str:
    def code(s: str) -> str:
        return "<code>" + escape(_safe(s)) + "</code>" if markdown else _safe(s)

    header = "## Callrift" if markdown else "Callrift"
    lines = [f"{header} · {code(r.baseline)} → {code(r.candidate)}", "", _summary(r)]
    if r.scope != "*":
        lines.extend(["", "Scope · " + code(r.scope)])
    if r.consumer is not None:
        lines.extend(["", code(r.consumer) + " · " + _coverage(r)])
    for f in r.findings:
        tag = f.level.upper()
        lines.extend(
            [
                "",
                ("### " if markdown else "") + tag + " · " + code(f.symbol),
                "",
                f"{code(f.example)} — {code(f.reason)}",
                "",
                "- Before  " + code(f.before) + " · " + code(f.defined_before),
                "- After   "
                + code(f.after or "Unavailable")
                + (" · " + code(f.defined_after) if f.defined_after else ""),
            ]
        )
        for site in f.sites:
            lines.append(
                f"- {site.level.title()} · {code(site.location)} · {code(site.call)} · {code(site.reason)}"
            )
    if not r.findings:
        lines.extend(["", "No incompatibilities found in the analyzed signatures."])
    if r.notes:
        label = f"{len(r.notes)} analysis notes"
        lines.extend(["", f"<details><summary>{label}</summary>" if markdown else label, ""])
        lines.extend("- " + code(note) for note in r.notes)
        if markdown:
            lines.extend(["", "</details>"])
    lines.extend(
        ["", "Static analysis only. Dynamic calls and runtime behavior require separate tests."]
    )
    return "\n".join(lines)


def _card(f: Finding) -> str:
    h = escape
    sites = "".join(
        f"<li><strong>{'Review · ' if s.level != f.level else ''}{h(_safe(s.location))}</strong> <code>{h(s.call)}</code>"
        f"<span>{h(s.reason)}</span></li>"
        for s in f.sites
    )
    impact = f'<ul class="sites">{sites}</ul>' if sites else ""
    return f"""<article class="{f.level}" data-sites="{len(f.sites)}">
      <div class="title"><span class="tag">{f.level.title()}</span><h3>{h(f.symbol)}</h3>
        <span class="rule">{h(f.code)}</span></div>
      <p>{h(f.reason[0].upper() + f.reason[1:])}</p>
      <div class="example"><span>Example</span><code>{h(f.example)}</code></div>
      {impact}
      <details><summary>Compare signatures</summary>
        <div class="diff"><div><small>Before · {h(_safe(f.defined_before))}</small><code>{h(f.before)}</code></div>
        <div><small>After · {h(_safe(f.defined_after or "unresolved"))}</small>
        <code>{h(f.after or "Unavailable")}</code></div></div>
      </details></article>"""


def _html(r: Report) -> str:
    consumer = ""
    if r.consumer is not None:
        consumer = f"<strong>{escape(_safe(r.consumer))}</strong> · {_coverage(r)}"
    notes = ""
    if r.notes:
        items = "".join(f"<li>{escape(_safe(n))}</li>" for n in r.notes)
        notes = f"<details class='notes'><summary>{len(r.notes)} analysis notes</summary><ul>{items}</ul></details>"
    parts = {
        "before": escape(_safe(r.baseline)),
        "after": escape(_safe(r.candidate)),
        "consumer": consumer,
        "count": str(len(r.findings)),
        "analyzed": str(r.analyzed),
        "breaking": str(r.breaking),
        "review": str(len(r.findings) - r.breaking),
        "affected": str(r.affected) if r.consumer is not None else "—",
        "scope": escape(_safe(r.scope)),
        "cards": "".join(_card(f) for f in r.findings),
        "notes": notes,
        "empty": "No matching changes."
        if r.findings
        else "No incompatibilities found in the analyzed signatures.",
    }
    template = files("callrift").joinpath("report.html").read_text(encoding="utf-8")
    return re.sub(r"{{(\w+)}}", lambda m: parts[m[1]], template)


def render(report: Report, fmt: str = "text") -> str:
    """Return text, Markdown, JSON or a standalone HTML document."""
    if fmt == "json":
        return json.dumps(report.as_dict(), indent=2, ensure_ascii=False)
    if fmt == "html":
        return _html(report)
    if fmt not in {"text", "markdown"}:
        raise ValueError(f"unknown format: {fmt}")
    return _plain(report, fmt == "markdown")
