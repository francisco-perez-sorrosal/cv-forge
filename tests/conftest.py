"""Shared test fixtures: synthetic (Tier 1) and real-data (Tier 2)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from cv_forge.data.local import load_local_dir
from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import (
    Education,
    Institution,
    Patent,
    Publication,
    Resume,
    SkillGroup,
    WorkEntry,
)
from cv_forge.models.semantics import SemanticOverlay, TopicTaxonomy
from cv_forge.render.renderers import render_html
from tests.support import minimal_data
from tests.support.html_page import Page, parse_page
from tests.support.html_page_data import with_outcomes, with_thesis_supervision


def _resolve_data_dir() -> Path | None:
    """Locate the real `cv` data checkout, if any.

    `$CV_DATA_DIR` wins when set (matches the CLI/server resolution
    convention). Otherwise fall back to a sibling `cv-data/` directory in
    this checkout -- a transition-period convenience only, removed once the
    data repo is fully split out. Returns `None` when neither is available,
    so real-data tests can skip explicitly instead of erroring.
    """
    env = os.environ.get("CV_DATA_DIR")
    if env:
        return Path(env)
    sibling = Path(__file__).parent.parent / "cv-data"
    return sibling if sibling.is_dir() else None


DATA_DIR = _resolve_data_dir()


# The browser suite needs a Chromium download, so a run of `tests/` leaves it
# out. Naming the directory, or a file in it, on the command line runs it:
# pytest never ignores a path it was asked for.
collect_ignore = ["browser"]


# --- Tier 1: Synthetic fixtures (no disk I/O) ---


@pytest.fixture
def minimal_institutions() -> list[Institution]:
    return minimal_data.institutions()


@pytest.fixture
def minimal_work() -> list[WorkEntry]:
    return minimal_data.work()


@pytest.fixture
def minimal_publications() -> list[Publication]:
    return minimal_data.publications()


@pytest.fixture
def minimal_patents() -> list[Patent]:
    return minimal_data.patents()


@pytest.fixture
def minimal_education() -> list[Education]:
    return minimal_data.education()


@pytest.fixture
def minimal_skills() -> list[SkillGroup]:
    return minimal_data.skills()


@pytest.fixture
def minimal_resume(
    minimal_institutions,
    minimal_work,
    minimal_publications,
    minimal_patents,
    minimal_education,
    minimal_skills,
) -> Resume:
    return minimal_data.resume_of(
        minimal_institutions,
        minimal_work,
        minimal_publications,
        minimal_patents,
        minimal_education,
        minimal_skills,
    )


@pytest.fixture
def minimal_taxonomy() -> TopicTaxonomy:
    return minimal_data.taxonomy()


@pytest.fixture
def minimal_semantics(minimal_taxonomy) -> SemanticOverlay:
    return minimal_data.semantics_over(minimal_taxonomy)


@pytest.fixture
def minimal_store(minimal_resume, minimal_semantics) -> ResumeStore:
    return ResumeStore(minimal_resume, minimal_semantics)


# --- The HTML page of the showcase resume ---


@pytest.fixture
def showcase_store(minimal_resume, minimal_semantics) -> ResumeStore:
    """The minimal resume plus the outcomes, goals, teams and thesis it lacks."""
    return ResumeStore(
        with_outcomes(minimal_resume), with_thesis_supervision(minimal_semantics)
    )


@pytest.fixture
def page(showcase_store) -> Page:
    """The showcase resume rendered as the public page."""
    return parse_page(render_html(showcase_store))


# --- Tier 2: Real data fixtures (session-scoped) ---


@pytest.fixture(scope="session")
def real_store() -> ResumeStore:
    if DATA_DIR is None:
        pytest.skip(
            "no real cv-data checkout found and $CV_DATA_DIR is unset -- "
            "set CV_DATA_DIR to a cv-data directory to run real-data tests"
        )
    snapshot = load_local_dir(DATA_DIR)
    return ResumeStore(snapshot.resume, snapshot.semantics)
