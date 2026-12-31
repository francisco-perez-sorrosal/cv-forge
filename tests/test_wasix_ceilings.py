"""The check that stops a deploy Wasmer Edge could not install."""

from __future__ import annotations

import io
import json
import urllib.request

import check_wasix_ceilings
import pytest
import yaml

LOCKED = "2.1.0"


@pytest.fixture
def lock_file(tmp_path):
    """Every package that is checked, locked at the same version."""
    wheels = [
        {"pypi": f"https://pypi.example/{name}.whl", "name": name, "version": LOCKED}
        for name in check_wasix_ceilings.PACKAGES
    ]
    project = {"pypi": "./", "name": "cv-forge"}
    installed = [
        {"conda": "python"},
        *({"pypi": w["pypi"]} for w in [project, *wheels]),
    ]
    path = tmp_path / "pixi.lock"
    path.write_text(
        yaml.safe_dump(
            {
                "environments": {"default": {"packages": {"linux-64": installed}}},
                "packages": [{"conda": "python"}, project, *wheels],
            }
        )
    )
    return path


@pytest.fixture
def index(monkeypatch):
    """Call it with the wheels the index lists, whichever package is asked for."""

    def listing(*wheels: str) -> None:
        page = "".join(f'<a href="../{wheel}#sha256=0">{wheel}</a>' for wheel in wheels)
        monkeypatch.setattr(
            urllib.request, "urlopen", lambda *_, **__: io.BytesIO(page.encode())
        )

    return listing


def report(capsys, lock_file) -> tuple[int, dict]:
    code = check_wasix_ceilings.main(["--lock-file", str(lock_file), "--json"])
    return code, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize(
    ("highest", "status", "code"),
    [
        ("2.1.0%2Bwasix.3", "ok", 0),
        ("2.0.9", "ceiling_exceeded", 1),
        ("2.10.0", "ceiling_stale", 2),
    ],
)
def test_the_lock_file_is_compared_with_the_highest_wheel(
    capsys, lock_file, index, highest, status, code
):
    index(
        "a_wheel-1.0-cp313-cp313-wasix_wasm32.whl",
        f"a_wheel-{highest}-cp313-abi3-wasix_wasm32.whl",
    )
    exit_code, said = report(capsys, lock_file)
    assert exit_code == said["exit_code"] == code
    assert {finding["status"] for finding in said["findings"]} == {status}


def test_a_wheel_for_another_python_or_platform_does_not_count(
    capsys, lock_file, index
):
    index(
        f"a_wheel-{LOCKED}-cp314-cp314-wasix_wasm32.whl",
        f"a_wheel-{LOCKED}-cp313-cp313-manylinux_2_28_x86_64.whl",
    )
    exit_code, said = report(capsys, lock_file)
    assert exit_code == 3
    assert "no cp313/wasix_wasm32 wheel" in said["findings"][0]["reason"]


def test_an_index_that_does_not_answer_is_not_a_pass(capsys, lock_file, monkeypatch):
    def refuse(*_, **__):
        raise TimeoutError("timed out")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    exit_code, said = report(capsys, lock_file)
    assert exit_code == 3
    assert "timed out" in said["findings"][0]["reason"]


@pytest.mark.parametrize("text", ["", "not: a lock file", "]"])
def test_a_lock_file_that_cannot_be_read_is_not_a_pass(capsys, tmp_path, text):
    path = tmp_path / "pixi.lock"
    path.write_text(text)
    exit_code, said = report(capsys, path)
    assert exit_code == 3
    assert "does not say what it installs" in said["error"]
