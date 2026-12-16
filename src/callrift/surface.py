"""Resolve Python definitions and in-tree re-exports from syntax alone."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from importlib.util import resolve_name
from typing import TypeAlias

from .binding import Signature
from .inputs import Unit

Function: TypeAlias = ast.FunctionDef | ast.AsyncFunctionDef
Definition: TypeAlias = Function | ast.ClassDef


@dataclass(frozen=True)
class Endpoint:
    signature: Signature
    location: str
    kind: str
    asynchronous: bool


@dataclass
class Surface:
    endpoints: dict[str, Endpoint] = field(default_factory=dict)
    opaque: set[str] = field(default_factory=set)
    notes: set[str] = field(default_factory=set)


def _exports(expr: ast.expr | None) -> set[str] | None:
    if isinstance(expr, (ast.List, ast.Tuple, ast.Set)):
        names = {
            e.value for e in expr.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)
        }
        if len(names) == len(expr.elts):
            return names
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        a, b = _exports(expr.left), _exports(expr.right)
        if a is not None and b is not None:
            return a | b
    return None


def _target(unit: Unit, node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    package = unit.module if unit.package else unit.module.rpartition(".")[0]
    try:
        return resolve_name("." * node.level + (node.module or ""), package)
    except ImportError:
        return ""


@dataclass
class Module:
    unit: Unit
    definitions: dict[str, Definition] = field(default_factory=dict)
    aliases: dict[str, tuple[str, str]] = field(default_factory=dict)
    exported_aliases: set[str] = field(default_factory=set)
    stars: list[str] = field(default_factory=list)
    explicit: set[str] | None = None
    dynamic: bool = False

    def __post_init__(self) -> None:
        for node in self.unit.tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self.definitions[node.name] = node
                self.aliases.pop(node.name, None)
            elif isinstance(node, ast.ImportFrom):
                target = _target(self.unit, node)
                for item in node.names:
                    if item.name == "*":
                        self.stars.append(target)
                    else:
                        local = item.asname or item.name
                        self.aliases[local] = (target, item.name)
                        if item.asname or self.unit.package:
                            self.exported_aliases.add(local)
                        self.definitions.pop(local, None)
            elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
                    names = _exports(node.value)
                    if isinstance(node, ast.AugAssign):
                        names = (
                            self.explicit | names
                            if self.explicit is not None and names is not None
                            else None
                        )
                    self.explicit = names
                    self.dynamic = names is None
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                f = node.value.func
                if (
                    isinstance(f, ast.Attribute)
                    and isinstance(f.value, ast.Name)
                    and f.value.id == "__all__"
                ):
                    self.dynamic = True
                    self.explicit = None

    def visible(self, name: str) -> bool:
        if self.explicit is not None:
            return name in self.explicit
        return not name.startswith("_")


def _decorator(expr: ast.expr) -> str:
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        return expr.attr
    return "unknown"


def _register(surface: Surface, key: str, path: str, fn: Function, kind: str) -> None:
    decorators = {_decorator(item) for item in fn.decorator_list}
    if kind == "method" and "staticmethod" in decorators:
        kind = "static"
    if kind == "method" and "classmethod" in decorators:
        kind = "class"
    bound = kind in {"method", "constructor", "class"}
    if decorators - {"staticmethod", "classmethod", "final", "override", "abstractmethod"} or (
        bound and not (fn.args.args or fn.args.posonlyargs or fn.args.vararg)
    ):
        surface.opaque.add(key)
        if "property" not in decorators:
            surface.notes.add(f"{key}: decorator or implicit receiver requires runtime resolution")
        return
    sig = Signature.from_ast(fn.args, bound=bound)
    surface.endpoints[key] = Endpoint(
        sig, f"{path}:{fn.lineno}", kind, isinstance(fn, ast.AsyncFunctionDef)
    )


def _record(surface: Surface, key: str, path: str, node: Definition) -> None:
    if not isinstance(node, ast.ClassDef):
        _register(surface, key, path, node, "function")
        return
    methods = {
        n.name: n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    if node.decorator_list or node.keywords or "__new__" in methods:
        surface.opaque.add(key)
        surface.notes.add(f"{key}: generated or custom constructor")
    elif "__init__" in methods:
        _register(surface, key, path, methods["__init__"], "constructor")
    else:
        surface.opaque.add(key)
    for name, fn in methods.items():
        if not name.startswith("_"):
            _register(surface, f"{key}.{name}", path, fn, "method")


def surface(units: list[Unit]) -> Surface:
    modules = {u.module: Module(u) for u in units}
    result = Surface()

    # Cache by module, so a diamond of re-exports costs linear graph visits.
    resolved: dict[str, dict[str, tuple[str, Definition]]] = {}

    def resolve(name: str) -> dict[str, tuple[str, Definition]]:
        if name in resolved:
            return resolved[name]
        mod = modules[name]
        # Publish local definitions before walking cyclic imports.
        local = {key: (mod.unit.path, value) for key, value in mod.definitions.items()}
        resolved[name] = local
        found: dict[str, tuple[str, Definition]] = {}
        for star in mod.stars:
            if star not in modules:
                result.notes.add(f"{name}: external wildcard import from {star or 'unknown'}")
                continue
            for key, item in resolve(star).items():
                if modules[star].visible(key):
                    found[key] = item
        for alias, (target, original) in mod.aliases.items():
            if target in modules and (match := resolve(target).get(original)):
                found[alias] = match
        found.update(local)
        resolved[name] = found
        return found

    for name, mod in sorted(modules.items()):
        if any(part.startswith("_") or not part.isidentifier() for part in name.split(".")):
            continue
        if mod.dynamic:
            result.notes.add(f"{name}: dynamic __all__, using public definitions")
        bindings = resolve(name)
        for key, (path, definition) in bindings.items():
            if mod.visible(key) and (
                mod.explicit is not None or key not in mod.aliases or key in mod.exported_aliases
            ):
                _record(result, f"{name}.{key}", path, definition)
        for key in (mod.explicit or set()) | set(mod.aliases):
            if key not in bindings and mod.visible(key):
                result.opaque.add(f"{name}.{key}")
    return result
