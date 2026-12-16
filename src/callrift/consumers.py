"""Recognize statically resolvable imports, constructors and direct base calls."""

from __future__ import annotations

import ast
from dataclasses import dataclass

from .binding import Call
from .inputs import Unit
from .surface import Endpoint, Function


@dataclass(frozen=True)
class Usage:
    symbol: str
    location: str
    call: Call | None


class Scanner(ast.NodeVisitor):
    def __init__(self, path: str, endpoints: dict[str, Endpoint]):
        self.path = path
        self.endpoints = endpoints
        self.aliases: dict[str, str] = {}
        self.base: str | None = None
        self.usages: list[Usage] = []

    def visit_Import(self, node: ast.Import) -> None:
        for item in node.names:
            root = item.name.split(".")[0]
            self.aliases[item.asname or root] = item.name if item.asname else root

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.level == 0 and node.module:
            for item in node.names:
                self.aliases[item.asname or item.name] = f"{node.module}.{item.name}"

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.aliases.pop(node.id, None)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.aliases.pop(node.name, None)
        prev, aliases = self.base, self.aliases
        self.base = self._name(node.bases[0]) if len(node.bases) == 1 else None
        self.aliases = aliases.copy()
        for stmt in node.body:
            self.visit(stmt)
        self.base, self.aliases = prev, aliases

    def visit_FunctionDef(self, node: Function) -> None:
        self.aliases.pop(node.name, None)
        self._function(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self._function(node)

    def _function(self, node: Function | ast.Lambda) -> None:
        args = node.args
        for default in [*args.defaults, *args.kw_defaults]:
            if default is not None:
                self.visit(default)
        aliases = self.aliases
        self.aliases = aliases.copy()
        for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]:
            if arg:
                self.aliases.pop(arg.arg, None)
        if isinstance(node, ast.Lambda):
            self.visit(node.body)
        else:
            for stmt in node.body:
                self.visit(stmt)
        self.aliases = aliases

    def _name(self, node: ast.expr) -> str | None:
        if isinstance(node, ast.Name):
            return self.aliases.get(node.id)
        if isinstance(node, ast.Attribute) and (parent := self._name(node.value)):
            return f"{parent}.{node.attr}"
        return None

    def _target(self, fn: ast.expr) -> str | None:
        if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Call):
            constructor = fn.value
            if (
                isinstance(constructor.func, ast.Name)
                and constructor.func.id == "super"
                and not constructor.args
                and not constructor.keywords
                and self.base
            ):
                return self.base if fn.attr == "__init__" else f"{self.base}.{fn.attr}"
            if instance := self._name(constructor.func):
                return f"{instance}.{fn.attr}"
        name = self._name(fn)
        if name in self.endpoints and self.endpoints[name].kind == "method":
            return None  # an unbound method gets an explicit receiver
        return name

    def visit_Call(self, node: ast.Call) -> None:
        name = self._target(node.func)
        if name and name in self.endpoints:
            call = None
            keys = [kw.arg for kw in node.keywords if kw.arg is not None]
            if len(keys) == len(node.keywords) and not any(
                isinstance(a, ast.Starred) for a in node.args
            ):
                call = Call(len(node.args), tuple(sorted(keys)))
            self.usages.append(Usage(name, f"{self.path}:{node.lineno}", call))
        self.generic_visit(node)


def usages(units: list[Unit], endpoints: dict[str, Endpoint]) -> list[Usage]:
    found = []
    for unit in units:
        scanner = Scanner(unit.path, endpoints)
        scanner.visit(unit.tree)
        found.extend(scanner.usages)
    return found
