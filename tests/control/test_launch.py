"""Starting the control center: whose logins it takes, and what it leaves on disk."""

from __future__ import annotations

import os
import stat

import pytest

from cv_forge.control import launch
from cv_forge.control.launch import AlreadyRunningError, ControlServer, only_one_in
from tests.support.control_center import catalogue

LOGINS = ("WASMER_TOKEN", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")


def start(monkeypatch, home) -> list[set[str]]:
    """Start it with a server that ends at once; the logins it could still see."""
    seen: list[set[str]] = []
    monkeypatch.setenv(launch.HOME_VARIABLE, str(home))
    monkeypatch.setattr(
        ControlServer, "run", lambda _: seen.append(set(LOGINS) & set(os.environ))
    )
    launch.run(catalogue(), port=8765, model=None, open_browser=False)
    return seen


@pytest.mark.anyio
async def test_no_login_stays_in_the_environment(tmp_path, monkeypatch, capsys):
    for name in LOGINS:
        monkeypatch.setenv(name, "a-login-of-this-test")
    assert start(monkeypatch, tmp_path / "home") == [set()]
    assert "a-login-of-this-test" not in capsys.readouterr().out


@pytest.mark.anyio
async def test_its_folder_is_closed_to_others(tmp_path, monkeypatch):
    home = tmp_path / "deep" / "home"
    start(monkeypatch, home)
    assert stat.S_IMODE(home.stat().st_mode) == 0o700


def test_a_second_one_on_the_same_folder_is_refused(tmp_path):
    with only_one_in(tmp_path):
        with pytest.raises(AlreadyRunningError, match="already running"):
            with only_one_in(tmp_path):
                pass
    with only_one_in(tmp_path):
        pass
