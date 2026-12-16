"""Bounded source readers. Wheel members are never extracted or imported."""

from __future__ import annotations

import ast
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MAX_FILES = 5000
IGNORED = {"__pycache__", "venv", "node_modules", "build", "dist", "site-packages"}


class InputError(ValueError):
    """An input cannot be analyzed reliably."""


@dataclass(frozen=True)
class Unit:
    path: str
    module: str
    package: bool
    tree: ast.Module


def _raise(error: OSError) -> None:
    raise error


def _directory(root: Path) -> Iterator[tuple[str, bytes]]:
    prefix = root.resolve().name + "/" if (root / "__init__.py").is_file() else ""
    for folder, dirs, files in os.walk(root, onerror=_raise):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in IGNORED)
        for name in sorted(files):
            path = Path(folder) / name
            if not name.endswith(".py") or name.startswith(".") or path.is_symlink():
                continue
            if not path.is_file():
                continue
            with path.open("rb") as stream:
                yield prefix + path.relative_to(root).as_posix(), stream.read(MAX_FILE + 1)


def _wheel(path: Path) -> Iterator[tuple[str, bytes]]:
    with ZipFile(path) as archive:
        for member in sorted(archive.infolist(), key=lambda item: item.filename):
            name = member.filename
            if not name.endswith(".py"):
                continue
            parts = name.split("/")
            if any(p in ("", ".", "..") for p in parts) or "\\" in name or ":" in name:
                raise InputError(f"{path.name}: invalid wheel member path")
            if parts[0].endswith(".dist-info"):
                continue
            if parts[0].endswith(".data"):
                if len(parts) < 3 or parts[1] not in ("purelib", "platlib"):
                    continue
                name = "/".join(parts[2:])
            if member.file_size > MAX_FILE:
                raise InputError(f"{name}: Python file too large")
            with archive.open(member) as stream:
                yield name, stream.read(MAX_FILE + 1)


def _sources(path: Path) -> Iterator[tuple[str, bytes]]:
    if path.is_dir():
        yield from _directory(path)
    elif not path.is_file():
        raise InputError(f"{path}: file or directory not found")
    elif path.suffix == ".whl":
        yield from _wheel(path)
    elif path.suffix == ".py":
        with path.open("rb") as stream:
            yield path.name, stream.read(MAX_FILE + 1)
    else:
        raise InputError(f"{path}: expected a .py file, a source directory or a .whl file")


def read(path: Path) -> list[Unit]:
    units: list[Unit] = []
    total = 0
    seen: set[str] = set()
    try:
        for name, data in _sources(path):
            if len(data) > MAX_FILE:
                raise InputError(f"{name}: Python file too large")
            total += len(data)
            if total > MAX_TOTAL or len(units) >= MAX_FILES:
                raise InputError(f"{path}: source size or file count limit exceeded")
            filename = PurePosixPath(name)
            parts = filename.with_suffix("").parts
            package = parts[-1] == "__init__" and len(parts) > 1
            module = ".".join(parts[:-1] if package else parts)
            if module in seen:
                raise InputError(f"{name}: duplicate module '{module}'")
            seen.add(module)
            try:
                tree = ast.parse(data, filename=name)
            except SyntaxError as exc:
                raise InputError(f"{name}:{exc.lineno}: cannot parse Python ({exc.msg})") from exc
            units.append(Unit(name, module, package, tree))
    except InputError:
        raise
    except (OSError, BadZipFile, RuntimeError, ValueError, LookupError, OverflowError) as exc:
        raise InputError(f"{path}: {exc}") from exc
    if not units:
        raise InputError(f"{path}: no Python sources found")
    return units
