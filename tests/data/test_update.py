"""The edits that bring the data files up to date with the public record."""

from __future__ import annotations

import pytest

from cv_forge.data.public_record import (
    Grant,
    PatentRecord,
    PublicRecordError,
    ScholarWork,
)
from cv_forge.data.update import plan_update, read_patent_records
from cv_forge.models.resume import Patent, PatentStatus

RESUME = """\
# Kept by hand.
personal_info:
  name: Test Candidate
patents:
  - id: patent-gears-2024
    number: "18/000,001"
    title: Gears
    date: "2024"
    status: application  # as filed
    url: https://patents.google.com/patent/US20240000001A1/en
publications:
  - id: pub-widgets-2006
    name: "Widgets: A Highly-Available Framework"
    url: https://doi.org/10.1007/s00778-7
    citations: 7
  - id: pub-cogs-2010
    name: Cogs
    citations: 10
"""
SEMANTICS = "{}\n"
WORKS = (
    ScholarWork("Widgets: a {Highly-Available} framework", 10, "2006", None),
    ScholarWork("Cogs", 9, "2010", None),
)
PENDING = PatentRecord("18/000,001", None)
GRANTED = PatentRecord(
    "18/000,001",
    Grant("12,345,678", "2026", "https://patents.google.com/patent/US12345678B2/en"),
)


def _plan(resume=RESUME, semantics=SEMANTICS, works=WORKS, patent=PENDING):
    return plan_update(
        {"resume.yaml": resume, "resume-semantics.yaml": semantics},
        works,
        {"patent-gears-2024": patent},
    )


def test_only_the_values_change():
    update = _plan(patent=GRANTED)

    assert update.resume_text == (
        RESUME.replace("citations: 10", "citations: 9")
        .replace("citations: 7", "citations: 10")
        .replace('"18/000,001"', '"12,345,678"')
        .replace('"2024"', '"2026"')
        .replace("status: application", "status: granted")
        .replace("US20240000001A1", "US12345678B2")
    )
    assert update.notes == ()


def test_a_second_update_changes_nothing():
    first = _plan(patent=GRANTED)
    second = _plan(first.resume_text, patent=GRANTED)

    assert second.resume_text == first.resume_text
    assert second.changes == ()


def test_a_pending_application_stays_as_it_is():
    assert [change.field for change in _plan().changes] == ["citations", "citations"]


def test_a_paper_without_a_count_gets_one():
    resume = RESUME.replace("    name: Cogs\n    citations: 10\n", "    name: Cogs\n")
    assert "    citations: 9\n    name: Cogs\n" in _plan(resume).resume_text


def test_a_paper_listed_twice_has_the_count_of_the_cited_line():
    update = _plan(works=(*WORKS, ScholarWork("Cogs.", 0, "", None)))
    assert "citations: 9" in update.resume_text
    assert update.notes == ()


@pytest.mark.parametrize(
    "lines",
    [
        [ScholarWork("Cogs", 0, "", None)],
        [ScholarWork("Cogs", 9, "2010", None), ScholarWork("Cogs", 90, "2013", None)],
    ],
    ids=["count fell to zero", "two cited lines"],
)
def test_a_doubtful_count_is_reported_and_not_used(lines):
    update = _plan(works=(WORKS[0], *lines))
    assert "name: Cogs\n    citations: 10\n" in update.resume_text
    (note,) = update.notes
    assert "pub-cogs-2010" in note


def test_a_near_title_is_reported_and_not_used():
    works = (WORKS[0], ScholarWork("Cogs and wheels", 99, "2010", None))
    update = _plan(works=works)

    assert "name: Cogs\n    citations: 10\n" in update.resume_text
    (note,) = update.notes
    assert "pub-cogs-2010" in note


def test_a_typed_count_is_reported():
    (note,) = _plan(semantics="# Widgets paper (7 citations)\n{}\n").notes
    assert "resume-semantics.yaml line 1" in note


def test_a_grant_points_out_sentences_that_call_it_an_application():
    semantics = "{}\n# Patent filed.\n"
    assert _plan(semantics=semantics).notes == ()
    (note,) = _plan(semantics=semantics, patent=GRANTED).notes
    assert "resume-semantics.yaml line 2" in note


def test_granted_in_the_data_and_not_in_the_record_is_reported():
    update = _plan(RESUME.replace("status: application", "status: granted"))
    assert "status: granted" in update.resume_text
    (note,) = update.notes
    assert "patent-gears-2024" in note


def test_a_status_edited_by_hand_gets_the_rest_of_the_grant():
    resume = RESUME.replace("status: application", "status: granted")
    fields = [c.field for c in _plan(resume, patent=GRANTED).changes]
    assert fields[-3:] == ["number", "date", "url"]


def test_works_the_data_lacks_are_listed():
    works = (
        *WORKS,
        ScholarWork("Sprockets", 3, "2024", None),
        ScholarWork("Gears", 0, "2026", "19/000,002"),
        # The application of a patent the data has: Scholar can lag a grant.
        ScholarWork("Gears", 2, "2024", "18/000,001"),
    )
    assert _plan(works=works, patent=GRANTED).unlisted == (
        "Sprockets (2024)",
        "Gears (19/000,002)",
    )


def test_a_url_of_another_patent_is_refused(minimal_resume, monkeypatch):
    patent = Patent(
        id="patent-gears-2024",
        number="17/999,999",
        title="Gears",
        date="2024",
        status=PatentStatus.application,
        url="https://patents.google.com/patent/US20240000001A1/en",
    )
    monkeypatch.setattr("cv_forge.data.update.read_patent", lambda url: PENDING)
    with pytest.raises(PublicRecordError, match="17/999,999"):
        read_patent_records(minimal_resume.model_copy(update={"patents": [patent]}))
