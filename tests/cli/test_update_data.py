"""`cv-forge update-data`: what it writes, prints and returns."""

from __future__ import annotations

import json

import pytest

from cv_forge.cli import update_data
from cv_forge.cli.main import main
from cv_forge.data.public_record import PageRefusedError
from tests.support.public_pages import scholar_page

RESUME = """\
personal_info:
  name: Test Candidate
  profiles:
    - network: Google Scholar
      username: test
      url: https://scholar.google.com/citations?user=testAAAAJ
publications:
  - id: pub-cogs-2010
    name: Cogs
    citations: 10
"""


@pytest.fixture
def data_dir(tmp_path):
    (tmp_path / "resume.yaml").write_text(RESUME)
    return tmp_path


@pytest.fixture
def scholar_file(tmp_path):
    path = tmp_path / "profile.html"
    path.write_bytes(scholar_page(("Cogs", "Conf. on Cogs", 12, "2010")))
    return path


def test_writes_the_new_count_then_has_nothing_to_do(data_dir, scholar_file, capsys):
    command = ["update-data", "--data-dir", str(data_dir)]
    command += ["--scholar-page", str(scholar_file)]

    assert main(command) == 0
    assert "pub-cogs-2010  citations: 10 -> 12" in capsys.readouterr().out
    assert "citations: 12" in (data_dir / "resume.yaml").read_text()
    assert main([*command, "--check"]) == 0
    assert "up to date" in capsys.readouterr().out


def test_check_reports_and_writes_nothing(data_dir, scholar_file, capsys):
    command = ["update-data", "--check", "--json", "--data-dir", str(data_dir)]

    assert main([*command, "--scholar-page", str(scholar_file)]) == 4
    envelope = json.loads(capsys.readouterr().out)
    assert envelope["status"] == "failed"
    assert envelope["outputs"] == [
        {"entry_id": "pub-cogs-2010", "field": "citations", "old": "10", "new": "12"}
    ]
    assert (data_dir / "resume.yaml").read_text() == RESUME


def test_a_refusal_changes_nothing_and_says_what_to_do(data_dir, monkeypatch, capsys):
    def refuse(url):
        raise PageRefusedError(f"{url}: HTTP 429")

    monkeypatch.setattr(update_data, "fetch_page", refuse)

    assert main(["update-data", "--data-dir", str(data_dir)]) == 1
    message = capsys.readouterr().err
    assert "user=testAAAAJ" in message
    assert "--scholar-page" in message
    assert (data_dir / "resume.yaml").read_text() == RESUME


def test_no_data_directory_is_a_usage_error(monkeypatch):
    monkeypatch.delenv("CV_DATA_DIR", raising=False)
    assert main(["update-data"]) == 2
