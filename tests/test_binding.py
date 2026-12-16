"""Check our solver against actual calls to fixed, local Python functions."""

import ast
import inspect
from itertools import combinations, product

import pytest

from callrift.binding import Call, Signature, changed_binding, witness


def signature(text, *, bound=False):
    node = ast.parse(f"def f({text}): pass").body[0]
    return Signature.from_ast(node.args, bound=bound)


# The interpreter is an independent oracle for all 400 ordered pairs. Never
# execute arbitrary signatures or source from a package under comparison.
FUNCTIONS = [
    lambda: None,
    lambda a: None,
    lambda b: None,
    lambda a=0: None,
    lambda a, /: None,
    lambda a=0, /, **k: None,
    lambda a, /, b=0: None,
    lambda a, b: None,
    lambda a, b=0: None,
    lambda b=0, a=0: None,
    lambda a, *, b: None,
    lambda *, a=0, b=0: None,
    lambda *, b: None,
    lambda *a: None,
    lambda *args, b=0: None,
    lambda **kw: None,
    lambda *a, **k: None,
    lambda a, /, **kw: None,
    lambda a, **kw: None,
    lambda a=0, *args, b=0, **kw: None,
]


def accepts(fn, call):
    try:
        fn(*([None] * call.positional), **dict.fromkeys(call.keywords))
    except TypeError:
        return False
    return True


def test_witness_existence_and_minimality_against_interpreter():
    shapes = {
        Call(n, keys)
        for n in range(4)
        for k in range(4)
        for keys in combinations(("a", "b", "extra"), k)
    }
    allowed = {fn: {c for c in shapes if accepts(fn, c)} for fn in FUNCTIONS}
    signatures = {fn: signature(str(inspect.signature(fn))[1:-1]) for fn in FUNCTIONS}
    for before, after in product(FUNCTIONS, repeat=2):
        old, new = signatures[before], signatures[after]
        found = witness(old, new)
        failures = allowed[before] - allowed[after]
        assert bool(failures) == bool(found), (str(old), str(new))
        if found:
            assert accepts(before, found) and not accepts(after, found)
            assert found.rank[0] == min(c.rank[0] for c in failures)
            assert new.reject(found) and not old.reject(found)
        elif change := changed_binding(old, new):
            assert accepts(before, change[0]) and accepts(after, change[0])


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("x", "x, /", "positional-only"),
        ("*, token=None", "", "unexpected keyword"),
        ("x, /, **kw", "x, **kw", "multiple values"),
        ("*args", "a=0, b=0", "at most 2"),
        ("*, x=None", "*, x", "missing required"),
        ("**kw", "*, extra=None", "unexpected keyword 'extra1'"),
        ("x, **kw", "x, y=0, **kw", None),
        ("a=0, /, **kw", "a=0, /, **kw", None),
    ],
)
def test_edges(old, new, reason):
    old, new = signature(old), signature(new)
    call = witness(old, new)
    if reason:
        assert call is not None and reason in new.reject(call)
        assert not old.reject(call)
    else:
        assert call is None


def test_implicit_receiver_collision():
    old = signature("self, /, **kw", bound=True)
    new = signature("self, **kw", bound=True)
    assert witness(old, new) == Call(0, ("self",))


def test_display_omits_default_values_and_annotations():
    params = signature("a: str, /, b='sensitive', *rest, x, y=1, **kw")
    assert str(params) == "(a, /, b=..., *rest, x, y=..., **kw)"
    assert params.simplest().render("api.f") == "api.f(..., x=...)"
