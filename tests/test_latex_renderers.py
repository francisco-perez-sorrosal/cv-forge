"""Tests for LaTeX rendering: the document header and publications."""

from __future__ import annotations

import re

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import Location, Resume
from cv_forge.models.semantics import SemanticOverlay
from cv_forge.render.renderers import render_latex, render_tailored_latex
from tests.support.typeset import every_section_spec, with_publications_of_any_year

LATEX_VARIANTS = ("full", "tailored")

SAN_FRANCISCO = Location(
    city="San Francisco", region="CA", country_code="US", postal_code="94123"
)


# --- Document header ---


class TestDocumentHeader:
    @pytest.mark.parametrize(
        ("location", "address"),
        [
            pytest.param(
                SAN_FRANCISCO,
                r"\address{94123 San Francisco, CA (US)}",
                id="no street",
            ),
            pytest.param(
                SAN_FRANCISCO.model_copy(update={"address": "1 Main St"}),
                r"\address{1 Main St}{94123 San Francisco, CA (US)}",
                id="street on its own line",
            ),
            pytest.param(Location(city="Madrid"), r"\address{Madrid}", id="city only"),
            pytest.param(Location(country_code="ES"), r"\address{ES}", id="country"),
        ],
    )
    def test_address_prints_the_lines_the_data_has(
        self, location, address, minimal_resume, minimal_semantics
    ):
        source = _latex_with_personal_info(
            minimal_resume, minimal_semantics, location=location
        )
        assert _lines_starting_with(r"\address", source) == [address]

    def test_no_address_line_without_a_location(self, minimal_store):
        assert _lines_starting_with(r"\address", render_latex(minimal_store)) == []

    def test_homepage_line_carries_the_url(self, minimal_resume, minimal_semantics):
        source = _latex_with_personal_info(
            minimal_resume, minimal_semantics, url="https://example.com/"
        )
        assert _lines_starting_with(r"\homepage", source) == [
            r"\homepage{https://example.com/}"
        ]

    def test_no_homepage_line_without_a_url(self, minimal_store):
        assert _lines_starting_with(r"\homepage", render_latex(minimal_store)) == []

    def test_profile_without_username_is_left_out(self, minimal_store):
        # The fixture profiles carry a URL only; an empty handle would print
        # an icon with no text.
        assert _lines_starting_with(r"\social", render_latex(minimal_store)) == []

    @pytest.mark.parametrize("variant", LATEX_VARIANTS)
    def test_email_address_stays_out_of_the_document(self, variant, minimal_store):
        assert "test@example.com" not in _latex_sources(minimal_store)[variant]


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


def _latex_with_personal_info(
    resume: Resume, semantics: SemanticOverlay, **changes: object
) -> str:
    personal_info = resume.personal_info.model_copy(update=changes)
    changed = resume.model_copy(update={"personal_info": personal_info})
    return render_latex(ResumeStore(changed, semantics))


def _lines_starting_with(prefix: str, source: str) -> list[str]:
    return [line for line in source.splitlines() if line.startswith(prefix)]


def _publications_listed(source: str) -> list[str]:
    return re.findall(r"^\\item \\textit\{(.+)\}\. In ", source, re.MULTILINE)
