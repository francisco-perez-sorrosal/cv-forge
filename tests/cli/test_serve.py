"""`cv-forge serve`: the data it starts with, and why it may not start.

No port is bound: what the app answers is in `tests/mcp/`.
"""

from __future__ import annotations

import pytest
import yaml

from cv_forge.cli.main import main
from cv_forge.data.provider import CvDataProvider, Pinned
from cv_forge.mcp import app as mcp_app


@pytest.fixture
def data_dir(tmp_path):
    resume = yaml.dump({"personal_info": {"name": "Serve Test"}})
    (tmp_path / "resume.yaml").write_text(resume)
    return tmp_path


@pytest.fixture
def served(monkeypatch) -> list[CvDataProvider]:
    """Stands in for the HTTP server and notes the data it was to serve."""
    providers: list[CvDataProvider] = []
    monkeypatch.setattr(
        mcp_app, "serve_http", lambda app, **_: providers.append(app.state.provider)
    )
    return providers


def test_a_directory_is_served_without_asking_for_releases(data_dir, served):
    command = ["serve", "--transport", "http", "--data-dir", str(data_dir)]

    assert main(command) == 0
    (provider,) = served
    assert provider.state == Pinned()
    assert provider.store.resume.personal_info.name == "Serve Test"


def test_the_directory_may_come_from_the_environment(data_dir, served, monkeypatch):
    monkeypatch.setenv("CV_DATA_DIR", str(data_dir))

    assert main(["serve", "--transport", "http"]) == 0
    (provider,) = served
    assert provider.state == Pinned()


def test_malformed_data_names_the_file_and_the_field(tmp_path, monkeypatch, capsys):
    (tmp_path / "resume.yaml").write_text("personal_info: 12345\n")
    monkeypatch.setenv("CV_DATA_DIR", str(tmp_path))

    assert main(["serve"]) == 3
    said = capsys.readouterr().err
    assert str(tmp_path) in said
    assert "personal_info" in said
    assert "CV_REFRESH_INTERVAL" not in said


def test_an_interval_that_is_no_number_names_the_variable(
    data_dir, monkeypatch, capsys
):
    monkeypatch.setenv("CV_DATA_DIR", str(data_dir))
    monkeypatch.setenv("CV_REFRESH_INTERVAL", "not-a-number")

    assert main(["serve"]) == 1
    said = capsys.readouterr().err
    assert "invalid CV_REFRESH_INTERVAL" in said
    assert "is not valid" not in said


def test_a_directory_without_a_resume_says_where_one_may_be(tmp_path, capsys):
    assert main(["serve", "--data-dir", str(tmp_path)]) == 1
    said = capsys.readouterr().err
    assert "no CV data directory found" in said
    assert "CV_DATA_DIR" in said
