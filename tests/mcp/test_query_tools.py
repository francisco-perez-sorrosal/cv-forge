"""The tools that find entries: by employer, by dates, by topic and by section."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from cv_forge.data.provider import CvDataProvider
from cv_forge.data.snapshot import CvDataSnapshot, LocalDir
from cv_forge.mcp.server import bound_provider
from cv_forge.mcp.tools.query import list_entry_ids, query_work
from cv_forge.mcp.tools.semantic import get_entry_context, query_by_topic

ACME, UNIVERSITY = "Senior Engineer", "Researcher"
NOTHING = "No matching work entries found."


@pytest.fixture(autouse=True)
def served(minimal_resume, minimal_semantics):
    snapshot = CvDataSnapshot(
        minimal_resume, minimal_semantics, LocalDir(Path("/data")), datetime.now(UTC)
    )
    with bound_provider(CvDataProvider(snapshot, fetcher=None)):
        yield


@pytest.mark.parametrize("company", ["Acme Corp", "acme", "Acme Inc."])
def test_work_is_found_by_any_name_of_the_employer(company):
    found = query_work(company=company, enrich=False)
    assert ACME in found
    assert UNIVERSITY not in found


@pytest.mark.parametrize(
    "asked",
    [{"company": "Unknown Corp"}, {"start_year": "1900", "end_year": "1901"}],
)
def test_no_work_found_is_said(asked):
    assert query_work(**asked) == NOTHING


def test_work_is_found_when_its_dates_overlap():
    assert ACME in query_work(start_year="2020", end_year="2022", enrich=False)


def test_work_is_found_by_the_topic_of_one_of_its_projects():
    assert ACME in query_work(topic="ai.ml.classification", enrich=False)


def test_a_topic_lists_what_is_under_it():
    assert "- proj-widget: Widget Builder" in query_by_topic("ai")
    assert "proj-widget" not in query_by_topic("ai.ml", include_subtopics=False)


def test_entries_are_listed_by_section():
    assert list_entry_ids("Skills") == "- skill-programming: Programming"
    assert "Unknown section 'Nope'. Available: work," in list_entry_ids("Nope")


def test_the_context_of_an_entry_shows_only_what_there_is():
    context = get_entry_context("lang-en")
    assert context == "## Context for lang-en"
