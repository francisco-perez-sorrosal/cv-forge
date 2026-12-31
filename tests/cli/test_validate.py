"""`cv-forge validate`: what it finds, how it says so, and its exit code.

The misspelled `inst-yahooo` is one letter away from an institution of the
real data, so there is something to suggest.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from cv_forge.cli.main import main

# --- Fixtures: data-dir builders ---


def _write_resume(
    data_dir: Path, *, institutions: list[dict], work: list[dict]
) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "resume.yaml").write_text(
        yaml.dump(
            {
                "personal_info": {"name": "CLI Validate Test Candidate"},
                "institutions": institutions,
                "work": work,
            }
        )
    )


def _valid_data_dir(tmp_path: Path) -> Path:
    data_dir = tmp_path / "cv-data"
    _write_resume(
        data_dir,
        institutions=[
            {"id": "inst-yahoo", "name": "Yahoo", "type": "company"},
        ],
        work=[
            {
                "id": "work-yahoo-2021",
                "institution_id": "inst-yahoo",
                "position": "Engineer",
                "start_date": "2021",
            }
        ],
    )
    return data_dir


def _unknown_institution_data_dir(tmp_path: Path) -> Path:
    """A work entry names "inst-yahooo" where the data declares "inst-yahoo"."""
    data_dir = tmp_path / "cv-data"
    _write_resume(
        data_dir,
        institutions=[
            {"id": "inst-yahoo", "name": "Yahoo", "type": "company"},
        ],
        work=[
            {
                "id": "work-yahoo-2021",
                "institution_id": "inst-yahooo",
                "position": "Engineer",
                "start_date": "2021",
            }
        ],
    )
    return data_dir


def _malformed_start_date_data_dir(tmp_path: Path) -> Path:
    data_dir = tmp_path / "cv-data"
    _write_resume(
        data_dir,
        institutions=[
            {"id": "inst-yahoo", "name": "Yahoo", "type": "company"},
        ],
        work=[
            {
                "id": "work-yahoo-2021",
                "institution_id": "inst-yahoo",
                "position": "Engineer",
                "start_date": "March 2019",
            }
        ],
    )
    return data_dir


# --- Valid data: exit 0 ---


class TestValidDataDirectory:
    def test_exits_zero_on_a_minimal_valid_data_dir(self, tmp_path):
        data_dir = _valid_data_dir(tmp_path)
        code = main(["validate", "--data-dir", str(data_dir)])
        assert code == 0


# --- Unknown cross-reference: exit 3, xref.* finding, did-you-mean hint ---


class TestUnknownInstitutionReference:
    def test_exits_with_data_invalid_code(self, tmp_path):
        data_dir = _unknown_institution_data_dir(tmp_path)
        code = main(["validate", "--data-dir", str(data_dir)])
        assert code == 3

    def test_json_findings_name_the_offending_pointer_with_a_did_you_mean_hint(
        self, tmp_path, capsys
    ):
        data_dir = _unknown_institution_data_dir(tmp_path)
        main(["validate", "--data-dir", str(data_dir), "--json"])
        envelope = json.loads(capsys.readouterr().out)
        findings = envelope["findings"]
        xref_findings = [f for f in findings if f["code"].startswith("xref.")]
        assert len(xref_findings) == 1
        finding = xref_findings[0]
        # The pointer must resolve to the offending institution reference on
        # the first (only) work entry -- not merely "somewhere in the doc".
        assert finding["pointer"].startswith("/work/0/institution")
        assert "inst-yahooo" in finding["message"]
        assert "inst-yahoo" in finding["hint"]


# --- Malformed field value: exit 3, schema.* finding ---


class TestMalformedStartDate:
    def test_exits_with_data_invalid_code(self, tmp_path):
        data_dir = _malformed_start_date_data_dir(tmp_path)
        code = main(["validate", "--data-dir", str(data_dir)])
        assert code == 3

    def test_json_findings_name_the_offending_pointer_as_a_schema_finding(
        self, tmp_path, capsys
    ):
        data_dir = _malformed_start_date_data_dir(tmp_path)
        main(["validate", "--data-dir", str(data_dir), "--json"])
        envelope = json.loads(capsys.readouterr().out)
        findings = envelope["findings"]
        schema_findings = [f for f in findings if f["code"].startswith("schema.")]
        assert len(schema_findings) == 1
        finding = schema_findings[0]
        assert finding["pointer"] == "/work/0/start_date"
        assert "March 2019" in finding["message"]


# --- The JSON envelope ---


class TestJsonEnvelopeShape:
    def test_failure_envelope_has_the_documented_keys_and_failed_status(
        self, tmp_path, capsys
    ):
        data_dir = _unknown_institution_data_dir(tmp_path)
        code = main(["validate", "--data-dir", str(data_dir), "--json"])
        assert code == 3
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["command"] == "validate"
        assert envelope["status"] == "failed"
        assert envelope["cv_forge_version"]
        assert envelope["data_origin"]["kind"]
        assert envelope["outputs"] == []
        assert len(envelope["findings"]) >= 1


# --- What goes to stdout, and what to stderr ---


class TestStdoutDisciplineWithoutJson:
    def test_stdout_is_empty_and_findings_go_to_stderr_on_failure(
        self, tmp_path, capsys
    ):
        data_dir = _unknown_institution_data_dir(tmp_path)
        code = main(["validate", "--data-dir", str(data_dir)])
        assert code == 3
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "inst-yahooo" in captured.err
