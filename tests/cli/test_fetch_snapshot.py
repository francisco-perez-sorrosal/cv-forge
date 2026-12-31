"""`cv-forge fetch-snapshot`: which files it writes, and when it writes none."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from cv_forge.cli import fetch_snapshot
from cv_forge.cli.main import main
from tests.support.releases import ScriptedReleases, manifest, unavailable

TARGET_FILENAMES = ("resume.yaml", "resume-semantics.yaml", "release.json")


@pytest.fixture
def released(monkeypatch):
    """Makes *releases* what the command finds, and notes what it asked for."""

    def release(releases: ScriptedReleases) -> list[dict]:
        asked: list[dict] = []
        monkeypatch.setattr(
            fetch_snapshot,
            "GitHubReleaseFetcher",
            lambda **options: asked.append(options) or releases,
        )
        return asked

    return release


class TestWritesExactlyTheThreeNamedAssets:
    def test_success_writes_only_the_three_target_files_with_fetched_bytes(
        self, tmp_path, released
    ):
        payloads = {
            "resume.yaml": b"personal_info: {name: Snapshot Candidate}\n",
            "resume-semantics.yaml": b"topics: []\n",
            "release.json": b'{"schema_version": 1, "tag": "2026.09.13"}',
        }
        released(ScriptedReleases(manifest("2026.09.13"), payloads))

        out_dir = tmp_path / "snapshot"
        code = main(["fetch-snapshot", "-o", str(out_dir)])

        assert code == 0
        written = {p.name for p in out_dir.iterdir()}
        assert written == set(TARGET_FILENAMES)
        for name, expected_bytes in payloads.items():
            assert (out_dir / name).read_bytes() == expected_bytes


class TestTagOption:
    def test_the_release_asked_for_is_the_one_fetched(self, tmp_path, released):
        asked = released(
            ScriptedReleases(
                manifest("2025.01.01"), dict.fromkeys(TARGET_FILENAMES, b"x")
            )
        )

        code = main(
            ["fetch-snapshot", "--tag", "2025.01.01", "-o", str(tmp_path / "snap")]
        )

        assert code == 0
        assert [options["tag"] for options in asked] == ["2025.01.01"]


class TestArtifactUnavailable:
    def test_unavailable_resume_exits_1_names_download_url_and_writes_nothing(
        self, tmp_path, released, capsys
    ):
        released(
            ScriptedReleases(
                manifest("2026.09.13"),
                {
                    "resume.yaml": unavailable("resume.yaml"),
                    "resume-semantics.yaml": b"topics: []\n",
                    "release.json": b"{}",
                },
            )
        )

        out_dir = tmp_path / "snapshot"
        code = main(["fetch-snapshot", "-o", str(out_dir)])

        assert code == 1
        err = capsys.readouterr().err
        assert "releases/latest/download/resume.yaml" in err
        assert not out_dir.exists()

    def test_a_release_whose_manifest_is_malformed_writes_nothing(
        self, tmp_path, released, capsys
    ):
        whole = dict.fromkeys(TARGET_FILENAMES, b"x")
        released(ScriptedReleases(unavailable("release.json"), whole))

        assert main(["fetch-snapshot", "-o", str(tmp_path / "snapshot")]) == 1
        assert "release.json" in capsys.readouterr().err
        assert not (tmp_path / "snapshot").exists()


class TestJsonEnvelope:
    def test_success_envelope_lists_three_outputs_each_with_a_valid_sha256(
        self, tmp_path, released, capsys
    ):
        payloads = {name: f"{name}-body".encode() for name in TARGET_FILENAMES}
        released(ScriptedReleases(manifest("2026.09.13"), payloads))

        out_dir = tmp_path / "snapshot"
        code = main(["fetch-snapshot", "-o", str(out_dir), "--json"])

        assert code == 0
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["command"] == "fetch-snapshot"
        assert envelope["status"] == "ok"
        outputs = envelope["outputs"]
        assert len(outputs) == 3
        assert {Path(o["path"]).name for o in outputs} == set(TARGET_FILENAMES)
        for output in outputs:
            digest = hashlib.sha256(Path(output["path"]).read_bytes()).hexdigest()
            assert output["sha256"] == digest
