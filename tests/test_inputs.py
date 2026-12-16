from zipfile import ZipFile

import pytest

from callrift import InputError, compare, inputs


def test_ignores_cache_and_virtual_env(tmp_path):
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "no.py").write_text("bad syntax")
    (tmp_path / "lib.py").write_bytes(b"# coding: latin-1\ndef caf\xe9(): pass\n")
    assert compare(tmp_path, tmp_path).analyzed == 1


def test_ignores_symlinks(tmp_path):
    (tmp_path / "main.py").touch()
    try:
        (tmp_path / "link.py").symlink_to(tmp_path / "main.py")
    except OSError:
        pytest.skip("symlinks unavailable")
    assert len(inputs.read(tmp_path)) == 1


@pytest.mark.parametrize(
    ("name", "data", "reason"),
    [
        ("broken.py", b"def x(", "cannot parse"),
        ("bad.whl", b"invalid", "zip file"),
        ("wrong.txt", b"file", "expected"),
        ("missing", None, "not found"),
        ("", None, "no Python"),
    ],
)
def test_bad_inputs(tmp_path, name, data, reason):
    path = tmp_path / name
    if data is not None:
        path.write_bytes(data)
    with pytest.raises(InputError, match=reason):
        inputs.read(path)


@pytest.mark.parametrize(
    "bad", ["../file.py", "foo/../file.py", r"abc\x.py", "/file.py", "C:/thing.py"]
)
def test_path_validation(tmp_path, bad):
    with ZipFile(tmp_path / "bad.whl", "w") as z:
        z.writestr(bad, "pass")
    with pytest.raises(InputError, match="member"):
        inputs.read(tmp_path / "bad.whl")


def test_wheel_install_paths_and_duplicates(tmp_path):
    path = tmp_path / "code.whl"
    with ZipFile(path, "w") as z:
        z.writestr("code.data/scripts/helper.py", "bad syntax")
        z.writestr("code.data/purelib/hello.py", "pass")
    assert inputs.read(path)[0].module == "hello"
    with ZipFile(path, "a") as z:
        z.writestr("hello/__init__.py", "pass")
    with pytest.raises(InputError, match="duplicate"):
        inputs.read(path)


@pytest.mark.parametrize(
    ("limit", "message"), [("MAX_FILES", "limit"), ("MAX_TOTAL", "limit"), ("MAX_FILE", "large")]
)
def test_resource_limits(tmp_path, monkeypatch, limit, message):
    monkeypatch.setattr(inputs, limit, 0)
    (tmp_path / "main.py").write_text("pass")
    with ZipFile(tmp_path / "code.whl", "w") as z:
        z.writestr("main.py", "pass")
    for root in [tmp_path, tmp_path / "code.whl"]:
        with pytest.raises(InputError, match=message):
            inputs.read(root)


def test_mismatched_source_roots(tmp_path):
    for name in ("new", "old"):
        (tmp_path / name).mkdir()
        (tmp_path / name / (name + ".py")).touch()
    with pytest.raises(InputError, match="root"):
        compare(tmp_path / "old", tmp_path / "new")
