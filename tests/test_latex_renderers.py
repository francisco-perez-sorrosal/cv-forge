"""Tests for LaTeX rendering: publications."""

from __future__ import annotations

import re

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.render.renderers import render_latex, render_tailored_latex
from tests.support.typeset import every_section_spec, with_publications_of_any_year

LATEX_VARIANTS = ("full", "tailored")


# --- Publications ---


class TestPublicationList:
    @pytest.fixture(params=LATEX_VARIANTS)
    def source(self, request, minimal_resume, minimal_semantics) -> str:
        store = ResumeStore(
            with_publications_of_any_year(minimal_resume), minimal_semantics
        )
        return _latex_sources(store)[request.param]

    def test_lists_every_publication_newest_first_whatever_its_year(self, source):
        assert _publications_listed(source) == [
            "Widgets at Scale",
            "Deep NLP for Widgets",
            "Widgets Without a Date",
        ]

    def test_lists_publications_when_no_position_is_academic(
        self, minimal_resume, minimal_semantics
    ):
        industry_only = minimal_resume.model_copy(
            update={"work": minimal_resume.work[:1]}
        )
        source = render_latex(ResumeStore(industry_only, minimal_semantics))
        assert _publications_listed(source) == ["Deep NLP for Widgets"]


@pytest.mark.integration
class TestRealData:
    @pytest.fixture(params=LATEX_VARIANTS)
    def source(self, request, real_store) -> str:
        return _latex_sources(real_store)[request.param]

    def test_lists_every_publication_in_the_data(self, source, real_store):
        assert len(_publications_listed(source)) == len(real_store.resume.publications)


def _latex_sources(store: ResumeStore) -> dict[str, str]:
    return {
        "full": render_latex(store),
        "tailored": render_tailored_latex(store, every_section_spec()),
    }


def _publications_listed(source: str) -> list[str]:
    return re.findall(r"^\\item \\textit\{(.+)\}\. In ", source, re.MULTILINE)
