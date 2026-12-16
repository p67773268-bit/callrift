"""Public comparison API. Reports contain names and shapes, never argument values."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Literal

from .binding import Call, changed_binding, rebound, witness
from .consumers import Usage, usages
from .inputs import InputError, read
from .surface import Endpoint, surface

Level = Literal["breaking", "review"]


@dataclass(frozen=True)
class Site:
    location: str
    call: str
    reason: str
    level: Level


@dataclass(frozen=True)
class Finding:
    symbol: str
    level: Level
    code: str
    reason: str
    example: str
    before: str
    after: str | None
    defined_before: str
    defined_after: str | None
    sites: tuple[Site, ...]


@dataclass(frozen=True)
class Report:
    baseline: str
    candidate: str
    consumer: str | None
    scope: str
    analyzed: int
    checked_calls: int
    skipped_calls: int
    findings: tuple[Finding, ...]
    notes: tuple[str, ...]

    @property
    def breaking(self) -> int:
        return sum(f.level == "breaking" for f in self.findings)

    @property
    def affected(self) -> int:
        return sum(len(f.sites) for f in self.findings)

    def fails(self, policy: str) -> bool:
        if policy == "affected" and self.consumer is None:
            raise ValueError("the affected policy requires a consumer")
        return {
            "breaking": bool(self.breaking),
            "review": bool(self.findings),
            "affected": bool(self.affected),
            "never": False,
        }[policy]

    def as_dict(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            **asdict(self),
            "breaking": self.breaking,
            "review": len(self.findings) - self.breaking,
            "affected": self.affected,
        }


def _label(endpoint: Endpoint) -> str:
    return ("async " if endpoint.asynchronous else "") + str(endpoint.signature)


def _diff(old: Endpoint, new: Endpoint | None, opaque: bool) -> tuple[Level, str, str, Call] | None:
    sig = old.signature
    if new is None:
        if opaque:
            return (
                "review",
                "unresolved",
                "definition can no longer be resolved statically",
                sig.simplest(),
            )
        return "breaking", "removed", "callable is absent from the public surface", sig.simplest()
    if old.asynchronous != new.asynchronous:
        return "breaking", "async", "call changed between sync and async", sig.simplest()
    if old.kind != new.kind:
        return "review", "descriptor", f"changed from {old.kind} to {new.kind}", sig.simplest()
    if sig == new.signature:
        return None
    failing = witness(sig, new.signature)
    if failing:
        reason = new.signature.reject(failing)
        assert reason
        return "breaking", "rejected", reason, failing
    if change := changed_binding(sig, new.signature):
        call, reason = change
        return "review", "rebound", reason, call
    return None


def _sites(
    name: str,
    uses: list[Usage],
    old: Endpoint,
    new: Endpoint | None,
    code: str,
    reason: str,
    level: Level,
) -> tuple[Site, ...]:
    if code == "unresolved":
        return ()
    sites = []
    for use in uses:
        # The caller already filters out unbound and unpacked shapes.
        call = use.call
        assert call is not None
        detail, severity = reason, level
        if code in {"rejected", "rebound"} and new is not None:
            if error := new.signature.reject(call):
                detail, severity = error, "breaking"
            elif movement := rebound(old.signature, new.signature, call):
                # A parameter swap can reject a mixed call and silently
                # redirect a fully positional call to the same function.
                detail, severity = movement, "review"
            else:
                continue
        sites.append(Site(use.location, call.render(name), detail, severity))
    return tuple(sites)


def compare(
    before: str | Path, after: str | Path, *, consumer: str | Path | None = None, scope: str = "*"
) -> Report:
    """Compare public call signatures in two Python source roots, files or wheels."""
    left, right = Path(before), Path(after)
    first, second = read(left), read(right)
    if left.is_file() and right.is_file() and left.suffix == right.suffix == ".py":
        second = [replace(second[0], module=first[0].module)]
    elif not {u.module.split(".")[0] for u in first} & {u.module.split(".")[0] for u in second}:
        raise InputError("no common import root. Compare matching packages or source roots")
    previous, current = surface(first), surface(second)
    selected = {key: ep for key, ep in previous.endpoints.items() if fnmatchcase(key, scope)}
    if not selected:
        raise InputError(f"no statically resolved baseline callables match {scope!r}")
    grouped: dict[str, list[Usage]] = defaultdict(list)
    skipped = checked = 0
    if consumer is not None:
        for use in usages(read(Path(consumer)), selected):
            if use.call is None or selected[use.symbol].signature.reject(use.call):
                skipped += 1
            else:
                checked += 1
                grouped[use.symbol].append(use)

    findings = []
    for name, old in sorted(selected.items()):
        new = current.endpoints.get(name)
        diff = _diff(old, new, name in current.opaque)
        if diff:
            level, code, reason, example = diff
            sites = _sites(name, grouped[name], old, new, code, reason, level)
            findings.append(
                Finding(
                    name,
                    level,
                    code,
                    reason,
                    example.render(name),
                    _label(old),
                    _label(new) if new else None,
                    old.location,
                    new.location if new else None,
                    sites,
                )
            )
    findings.sort(key=lambda f: (not f.sites, f.level, f.symbol))
    notes = previous.notes | current.notes
    return Report(
        left.name or left.resolve().name,
        right.name or right.resolve().name,
        Path(consumer).name if consumer else None,
        scope,
        len(selected),
        checked,
        skipped,
        tuple(findings),
        tuple(sorted(notes)),
    )
