"""Compare call shapes using the keyword constraints at each positional count."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from itertools import count


@dataclass(frozen=True)
class Call:
    positional: int
    keywords: tuple[str, ...] = ()

    def render(self, symbol: str) -> str:
        parts = ["..."] * self.positional + [f"{key}=..." for key in self.keywords]
        return f"{symbol}({', '.join(parts)})"

    @property
    def rank(self) -> tuple[int, int, tuple[str, ...]]:
        return self.positional + len(self.keywords), -self.positional, self.keywords


@dataclass(frozen=True)
class Signature:
    positions: tuple[str, ...]
    only: int  # number of leading positional-only parameters
    required: int  # number of leading positional parameters without a default
    named: tuple[str, ...]  # keyword-only
    mandatory: frozenset[str]
    varargs: str | None
    kwargs: str | None
    receiver: str | None = None  # bound positional-or-keyword parameter

    @classmethod
    def from_ast(cls, args: ast.arguments, *, bound: bool = False) -> Signature:
        pos = tuple(a.arg for a in args.posonlyargs + args.args)
        offset = int(bound and bool(pos))
        kw = tuple(a.arg for a in args.kwonlyargs)
        return cls(
            pos[offset:],
            max(0, len(args.posonlyargs) - offset),
            max(0, len(pos) - len(args.defaults) - offset),
            kw,
            frozenset(k for k, d in zip(kw, args.kw_defaults, strict=True) if d is None),
            args.vararg.arg if args.vararg else None,
            args.kwarg.arg if args.kwarg else None,
            pos[0] if offset and not args.posonlyargs else None,
        )

    def __str__(self) -> str:
        out = []
        for i, name in enumerate(self.positions):
            out.append(name if i < self.required else name + "=...")
            if i + 1 == self.only:
                out.append("/")
        if self.varargs:
            out.append("*" + self.varargs)
        elif self.named:
            out.append("*")
        out.extend(k if k in self.mandatory else k + "=..." for k in self.named)
        if self.kwargs:
            out.append("**" + self.kwargs)
        return "(" + ", ".join(out) + ")"

    def constraints(self, n: int) -> Constraints:
        if n > len(self.positions) and not self.varargs:
            return Constraints(error=f"accepts at most {len(self.positions)} positional arguments")
        if n < min(self.only, self.required):
            return Constraints(error=f"missing positional-only argument '{self.positions[n]}'")
        filled = frozenset(self.positions[self.only : n])
        if self.receiver:
            filled |= {self.receiver}
        return Constraints(
            required=self.mandatory.union(self.positions[n : self.required]),
            allowed=None
            if self.kwargs
            else frozenset(self.named + self.positions[max(n, self.only) :]),
            filled=filled,
        )

    def reject(self, call: Call) -> str | None:
        return self.constraints(call.positional).reject(frozenset(call.keywords))

    def simplest(self) -> Call:
        return Call(self.required, tuple(sorted(self.mandatory)))

    def keyword_names(self) -> set[str]:
        result = set(self.positions[self.only :]).union(self.named)
        if self.receiver:
            result.add(self.receiver)
        return result


@dataclass(frozen=True)
class Constraints:
    required: frozenset[str] = frozenset()
    allowed: frozenset[str] | None = None
    filled: frozenset[str] = frozenset()
    error: str | None = None

    def permits(self, key: str) -> bool:
        return key not in self.filled and (self.allowed is None or key in self.allowed)

    def reject(self, keys: frozenset[str]) -> str | None:
        if self.error:
            return self.error
        if duplicates := keys & self.filled:
            return f"multiple values for '{min(duplicates)}'"
        if self.allowed is not None and (extra := keys - self.allowed):
            return f"unexpected keyword '{min(extra)}'"
        if missing := self.required - keys:
            return f"missing required argument '{min(missing)}'"
        return None


def witness(before: Signature, after: Signature) -> Call | None:
    """Find a smallest call accepted before and rejected after, if one exists.

    For a fixed positional count, legal keyword sets form an interval under
    inclusion. Test its lower bound and one key from the difference of upper
    bounds. All names outside the two signatures are interchangeable.
    """
    if before == after:
        return None
    names = before.keyword_names() | after.keyword_names()
    extra = next(k for i in count() if (k := f"extra{i or ''}") not in names)
    probe = [*sorted(names), extra]
    end = len(before.positions)
    if before.varargs:
        end = max(end, len(after.positions)) + 1
    best = None
    for n in range(min(before.only, before.required), end + 1):
        old, new = before.constraints(n), after.constraints(n)
        keys = old.required
        if not new.reject(keys):
            # A formerly optional keyword can be banned or collide with a
            # parameter now bound positionally.
            lost = next((k for k in probe if old.permits(k) and not new.permits(k)), None)
            if lost is None:
                continue
            keys = keys | {lost}
        candidate = Call(n, tuple(sorted(keys)))
        if best is None or candidate.rank < best.rank:
            best = candidate
    return best


def rebound(before: Signature, after: Signature, call: Call) -> str | None:
    """Report potential silent movement of positional values or keyword capture."""
    for i in range(call.positional):
        old = before.positions[i] if i < len(before.positions) else "*args"
        new = after.positions[i] if i < len(after.positions) else "*args"
        if old != new and (
            old in after.positions or new in before.positions or "*args" in (old, new)
        ):
            return f"positional argument {i + 1} moves from '{old}' to '{new}'"
    for key in call.keywords:
        if key in before.keyword_names() and key not in after.keyword_names():
            return f"'{key}' now goes into **kwargs"
        if key in after.keyword_names() and key not in before.keyword_names():
            return f"'{key}' no longer goes into **kwargs"
    return None


def changed_binding(before: Signature, after: Signature) -> tuple[Call, str] | None:
    """Look for an accepted call whose binding changed after inclusion is known."""
    n = len(before.positions)
    if before.varargs:
        n = max(n, len(after.positions))
    call = Call(n, tuple(sorted(before.mandatory)))
    if reason := rebound(before, after, call):
        return call, reason
    n = min(before.only, before.required)
    old = before.constraints(n)
    for key in sorted(before.keyword_names() ^ after.keyword_names()):
        if old.permits(key):
            call = Call(n, tuple(sorted(old.required | {key})))
            if reason := rebound(before, after, call):
                return call, reason
    return None
