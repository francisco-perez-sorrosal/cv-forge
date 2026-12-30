"""Tests for `cv-forge control`: what it needs before it starts.

The server itself is never started here. What it does once it runs is in
`tests/control/` and `tests/browser/test_control_center.py`.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

from cv_forge.cli.main import main
from cv_forge.control import launch
from tests.support.two_page_data import RESUME, spec_with


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    public = spec_with().model_dump(mode="json", by_alias=True, exclude_none=True)
    (tmp_path / "resume.yaml").write_text(yaml.safe_dump(RESUME))
    (tmp_path / "resume-semantics.yaml").write_text("{}")
    (tmp_path / "two-page.yaml").write_text(yaml.safe_dump(public))
    return tmp_path


@pytest.fixture
def started(monkeypatch) -> list[dict]:
    """Stands in for the server and notes what it was asked for."""
    runs: list[dict] = []
    monkeypatch.setattr(
        launch,
        "run",
        lambda catalogue, **options: runs.append({"catalogue": catalogue, **options}),
    )
    return runs


def test_starts_on_the_data_it_was_given(data_dir, started):
    assert main(["control", "--data-dir", str(data_dir), "--no-open"]) == 0
    (run,) = started
    assert run["catalogue"].resume.personal_info.name == "Ana Test"
    assert (run["port"], run["open_browser"]) == (launch.DEFAULT_PORT, False)


def test_says_which_file_is_missing(data_dir, started, capsys):
    (data_dir / "two-page.yaml").unlink()
    assert main(["control", "--data-dir", str(data_dir)]) == 2
    assert "two-page.yaml" in capsys.readouterr().err
    assert started == []


def test_a_broken_file_starts_nothing(data_dir, started, capsys):
    (data_dir / "two-page.yaml").write_text("summary: 3")
    assert main(["control", "--data-dir", str(data_dir)]) == 1
    assert "TwoPageSpec" in capsys.readouterr().err
    assert started == []


def test_a_second_one_is_told_about_the_first(data_dir, monkeypatch, capsys):
    def refuse(*_, **__):
        raise launch.AlreadyRunningError("a control center is already running on /home")

    monkeypatch.setattr(launch, "run", refuse)
    assert main(["control", "--data-dir", str(data_dir)]) == 1
    assert "cv-forge: a control center is already running" in capsys.readouterr().err


def test_asks_for_the_data_directory(monkeypatch, started, capsys):
    monkeypatch.delenv("CV_DATA_DIR", raising=False)
    assert main(["control"]) == 2
    assert "--data-dir" in capsys.readouterr().err


def test_without_the_optional_packages_it_says_how_to_get_them(
    data_dir, monkeypatch, capsys
):
    monkeypatch.delitem(sys.modules, "cv_forge.control.launch")
    monkeypatch.delattr("cv_forge.control.launch")
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", None)
    for name in [n for n in sys.modules if n.startswith("cv_forge.control.agent")]:
        monkeypatch.delitem(sys.modules, name)
    assert main(["control", "--data-dir", str(data_dir)]) == 5
    said = capsys.readouterr().err
    assert "claude_agent_sdk" in said and "pixi run -e control" in said
