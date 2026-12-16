from pathlib import Path
from zipfile import ZipFile

import pytest

from callrift import InputError, compare


def write(path: Path, source: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    return path


def package(tmp_path, old, new, client="", **opts):
    a = write(tmp_path / "a" / "pkg.py", old)
    b = write(tmp_path / "b" / "pkg.py", new)
    consumer = write(tmp_path / "client.py", client) if client else None
    return compare(a, b, consumer=consumer, **opts)


@pytest.mark.parametrize(
    ("old", "new", "level", "code"),
    [
        ("def f(x): pass", "", "breaking", "removed"),
        ("def f(x): pass", "async def f(x): pass", "breaking", "async"),
        ("def f(a,b,/): pass", "def f(b,a,/): pass", "review", "rebound"),
        ("def f(*, a=1, **kw): pass", "def f(**kw): pass", "review", "rebound"),
        ("def f(x): pass", "@wrapper\ndef f(x): pass", "review", "unresolved"),
        ("def f(*args): pass", "def f(a=0,*args): pass", "review", "rebound"),
        (
            "class A:\n def f(self): pass",
            "class A:\n @staticmethod\n def f(): pass",
            "review",
            "descriptor",
        ),
    ],
)
def test_change_categories(tmp_path, old, new, level, code):
    report = package(tmp_path, old, new)
    (finding,) = report.findings
    assert (finding.level, finding.code) == (level, code)
    assert report.fails("breaking") == (level == "breaking")
    assert report.fails("review")
    assert not report.fails("never")
    with pytest.raises(ValueError):
        report.fails("affected")


def test_widening_and_annotations_are_compatible(tmp_path):
    report = package(
        tmp_path,
        "def f(x, /, *, mode=False): pass",
        "def f(x: str, *, mode=True, token=None): pass\ndef new(): pass",
    )
    assert report.analyzed == 1
    assert not report.findings


def test_exports_relative_star_alias_literal_all_and_removal(tmp_path):
    for label in ("a", "b"):
        path = tmp_path / label / "pkg"
        write(
            path / "__init__.py",
            "from ._api import *\nfrom ._api import f as run\n__all__=['run'] + ['g']\n",
        )
        write(
            path / "_api.py",
            "def g(): pass\ndef f(x): pass\ndef hidden(): pass"
            if label == "a"
            else "def g(x): pass\ndef f(): pass",
        )
    report = compare(
        tmp_path / "a" / "pkg",
        tmp_path / "b" / "pkg",
        consumer=write(tmp_path / "c.py", "from pkg import run as go\ngo(42)"),
    )
    assert report.analyzed == 2 and report.breaking == 2
    assert report.findings[0].symbol == "pkg.run"
    assert report.findings[0].defined_before == "pkg/_api.py:2"
    assert report.findings[1].symbol == "pkg.g"
    assert report.affected == 1


def test_wheel_super_constructor_regression_without_importing(tmp_path):
    paths = [tmp_path / (n + ".whl") for n in ("old", "new", "app")]
    for path, args in zip(
        paths, ("self, *, app=None, url=None", "self, *, url=None"), strict=False
    ):
        with ZipFile(path, "w") as z:
            z.writestr("transport/__init__.py", "raise RuntimeError()\nfrom ._core import *")
            z.writestr("transport/_core.py", f"class Client:\n def __init__({args}): pass")
            z.writestr("transport.dist-info/tests.py", "invalid python!")
    with ZipFile(paths[-1], "w") as z:
        z.writestr(
            "app/client.py",
            "try:\n import transport\nexcept ImportError:\n raise\n"
            "class Custom(transport.Client):\n def __init__(self, app):\n"
            "  super().__init__(app=app, url='hidden')\n",
        )
    report = compare(*paths[:2], consumer=paths[2])
    assert report.checked_calls == 1 and report.fails("affected")
    (finding,) = report.findings
    assert finding.example == "transport.Client(app=...)"
    assert finding.sites[0].location == "app/client.py:7"
    assert "hidden" not in str(report.as_dict())


def test_bound_methods_and_classes(tmp_path):
    old = """class Client:
    def send(self, a): pass
    @classmethod
    def connect(cls, a): pass
    @staticmethod
    def check(a): pass
    @property
    def length(self): return 1
    def _private(self): return 2
"""
    client = """from pkg import Client as C
C().send(2)
C.connect(2)
C.check(2)
C.send(C(),2)
"""
    report = package(tmp_path, old, old.replace(", a", "").replace("check(a)", "check()"), client)
    assert report.analyzed == report.breaking == report.affected == 3
    assert all(f.before == "(a)" for f in report.findings)


def test_import_resolution_skips_unknown_unpacking_and_shadowing(tmp_path):
    client = """import pkg as p
from pkg import f
p.f(42)
f(a=1)
f()
f(42, other=True)
f(*args)
f(**kwargs)
def another(f):
    f(a=1)
def local():
    from pkg import f as g
    g(1)
f = print
f(a=1)
"""
    report = package(tmp_path, "def f(a=None): pass", "def f(): pass", client)
    assert report.checked_calls == 4
    assert report.skipped_calls == 3
    assert report.affected == 3
    assert [s.location for s in report.findings[0].sites] == [
        "client.py:3",
        "client.py:4",
        "client.py:13",
    ]


def test_impact_is_per_call_not_per_symbol(tmp_path):
    report = package(
        tmp_path,
        "def f(a=0,b=0):pass",
        "def f(b=0):pass",
        "from pkg import f\nf(b=1)\nf(a=1)\nf(1,2)",
    )
    assert report.affected == 2 and report.checked_calls == 3
    assert {s.reason for s in report.findings[0].sites} == {
        "unexpected keyword 'a'",
        "accepts at most 1 positional arguments",
    }


def test_scope_and_reexports_through_cycles(tmp_path):
    for root, sig in [("a", "x"), ("b", "")]:
        write(tmp_path / root / "pkg" / "__init__.py", "from .a import foo\nfrom .b import bar\n")
        write(tmp_path / root / "pkg" / "a.py", f"from .b import bar\ndef foo({sig}): pass")
        write(tmp_path / root / "pkg" / "b.py", f"from .a import foo\ndef bar({sig}): pass")
    report = compare(tmp_path / "a", tmp_path / "b", scope="pkg.foo")
    assert report.analyzed == report.breaking == 1


def test_dynamic_all_and_decorators_are_disclosed(tmp_path):
    src = """__all__=make_exports()
from external import *
@decorator
def f(*args): pass
@dataclass
class C: pass
def g(): pass
"""
    r = package(tmp_path, src, src)
    assert not r.findings
    assert r.analyzed == 1
    assert len(r.notes) == 4


def test_empty_scope_fails(tmp_path):
    with pytest.raises(InputError, match="baseline"):
        package(tmp_path, "def f(): pass", "", "", scope="pkg.unknown")


def test_swap_can_break_one_call_and_silently_move_another(tmp_path):
    report = package(
        tmp_path,
        "def route(origin, destination): pass",
        "def route(destination, origin): pass",
        "from pkg import route\nroute(1, 2)\nroute(1, destination=2)\nroute(origin=1, destination=2)",
    )
    (finding,) = report.findings
    assert report.affected == 2
    assert finding.code == "rejected"
    assert [(s.location, s.level) for s in finding.sites] == [
        ("client.py:2", "review"),
        ("client.py:3", "breaking"),
    ]
    assert "moves" in finding.sites[0].reason


def test_unresolved_candidate_is_not_counted_as_confirmed_impact(tmp_path):
    report = package(tmp_path, "def f(): pass", "@wrapper\ndef f(): pass", "import pkg\npkg.f()")
    assert not report.fails("affected")
    assert report.fails("review")
