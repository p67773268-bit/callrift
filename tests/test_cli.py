import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from callrift import __version__, compare
from callrift.cli import main
from callrift.render import render

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples"
BASE = [str(EXAMPLE / "before"), str(EXAMPLE / "after")]
DEMO = [*BASE, "--consumer", str(EXAMPLE / "consumer")]


def test_real_module_entrypoint():
    run = subprocess.run(
        [sys.executable, "-m", "callrift", *DEMO],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        encoding="utf-8",
    )
    assert run.returncode == 1
    assert run.stderr == ""
    assert "parcel.dispatch(..., express=...)" in run.stdout


def test_json_stdout(capsys):
    assert main([*DEMO, "--format", "json", "--fail-on", "never"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["schema_version"] == 1
    assert (output["analyzed"], output["breaking"], output["review"], output["affected"]) == (
        4,
        2,
        1,
        2,
    )
    assert output["findings"][0]["sites"][0]["location"] == "checkout.py:6"
    assert not any(value in str(output) for value in ["Recife", "Lisbon", str(ROOT)])


@pytest.mark.parametrize(
    ("scope", "policy", "status"),
    [
        ("parcel.dispatch", "breaking", 1),
        ("parcel.route", "breaking", 0),
        ("parcel.route", "review", 1),
        ("parcel.route", "affected", 1),
        ("parcel.track", "affected", 0),
        ("parcel.label", "breaking", 0),
    ],
)
def test_exit_code_matrix(tmp_path, scope, policy, status):
    dest = tmp_path / "résumé.md"
    assert (
        main([*DEMO, "--scope", scope, "--fail-on", policy, "-f", "markdown", "-o", str(dest)])
        == status
    )
    md = dest.read_text(encoding="utf-8")
    assert md.startswith("## Callrift") and scope in md


def test_error_paths(capsys, tmp_path):
    assert main(["unknown.py", "right.py"]) == 2
    assert "not found" in capsys.readouterr().err
    before = tmp_path / "before.py"
    before.write_text("def f(): pass")
    assert main([str(before), str(before), "-o", str(before)]) == 2
    assert "overwrite" in capsys.readouterr().err
    assert before.read_text() == "def f(): pass"
    with pytest.raises(SystemExit) as error:
        main([*BASE, "--fail-on", "affected"])
    assert error.value.code == 2


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0 and __version__ in capsys.readouterr().out


def test_renderers_do_not_turn_input_into_markup():
    report = compare(*BASE, consumer=EXAMPLE / "consumer")
    payload = "</code><script>alert(1)</script>{{cards}}"
    unsafe = replace(report, baseline=payload, consumer=payload, notes=(payload,))
    for fmt in ("html", "markdown"):
        result = render(unsafe, fmt)
        assert payload not in result and "&lt;script&gt;" in result
        assert "{{cards}}" in result  # no recursive interpolation
    assert "\x1b" not in render(replace(report, baseline="\x1b[0m"))
    with pytest.raises(ValueError):
        render(report, "xml")


def test_no_consumer_and_no_findings():
    report = compare(BASE[0], BASE[0])
    assert "No incompatibilities" in render(report, "html")
    assert "No incompatibilities" in render(report)
    assert 'class="affected"' in render(report, "html")


def test_output_cannot_overwrite_source_in_directory(tmp_path):
    path = tmp_path / "api.py"
    path.write_text("def f(): pass")
    assert main([str(tmp_path), str(tmp_path), "-o", str(path)]) == 2
    assert path.read_text() == "def f(): pass"
