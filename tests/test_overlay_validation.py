"""The overlay may name only entries and topics that exist."""

from __future__ import annotations

import yaml

from cv_forge.cli.main import main
from cv_forge.models.resume import EntryId
from cv_forge.models.semantics import (
    EntryAnnotations,
    ProficiencyLevel,
    SkillProficiency,
    TemporalRelevance,
)
from cv_forge.models.validation import validate_overlay


def test_accepts_an_overlay_whose_names_all_exist(minimal_resume, minimal_semantics):
    assert validate_overlay(minimal_resume, minimal_semantics) == []


def test_reports_an_annotation_of_an_unknown_entry(minimal_resume, minimal_semantics):
    overlay = minimal_semantics.model_copy(
        update={"annotations": [EntryAnnotations(entry_id=EntryId("work-acme-2032"))]}
    )

    [finding] = validate_overlay(minimal_resume, overlay)

    assert finding.code == "xref.unknown_entry"
    assert finding.hint == 'did you mean "work-acme-2023"?'


def test_reports_unknown_topics_wherever_they_are_used(
    minimal_resume, minimal_semantics
):
    overlay = minimal_semantics.model_copy(
        update={
            "temporal_relevance": [
                TemporalRelevance(topic_id="no.period", period="2020", weight=1.0)
            ],
            "skill_proficiency": [
                SkillProficiency(topic_id="no.skill", level=ProficiencyLevel.expert)
            ],
        }
    )

    findings = validate_overlay(minimal_resume, overlay)

    assert {finding.code for finding in findings} == {"xref.unknown_topic"}
    assert [finding.message.split('"')[1] for finding in findings] == [
        "no.period",
        "no.skill",
    ]


def test_validate_fails_on_an_annotation_with_an_unknown_topic(tmp_path, capsys):
    (tmp_path / "resume.yaml").write_text(
        yaml.dump(
            {
                "personal_info": {"name": "Overlay Test Candidate"},
                "projects": [{"id": "proj-widget", "name": "Widget"}],
            }
        )
    )
    (tmp_path / "resume-semantics.yaml").write_text(
        yaml.dump(
            {
                "annotations": [
                    {
                        "entryId": "proj-widget",
                        "topics": [
                            {
                                "topicId": "missing",
                                "confidence": 0.9,
                                "provenance": "human",
                            }
                        ],
                    }
                ]
            }
        )
    )

    code = main(["validate", "--data-dir", str(tmp_path)])

    assert code == 3
    assert "missing" in capsys.readouterr().err
