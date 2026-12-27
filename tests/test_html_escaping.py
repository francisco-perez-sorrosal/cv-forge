"""Tests that the HTML page prints free text as written.

Whatever a field holds, a browser must take it for text: in the page, in the
tab title, in attribute values and in the structured data.
"""

from __future__ import annotations

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.render.renderers import render_html
from tests.support.html_page import (
    Page,
    icon_text,
    meta_content,
    outline,
    parse_page,
    read_part,
    script_blocks,
    text_inside,
)
from tests.support.html_page_data import HOSTILE_MARKUP, page_holding
from tests.support.typeset import fields_not_printed_as_written, fields_on_the_page

PAGE_VARIANTS = ("enriched", "plain")

# For each way the page hands a value on, fields from across the page that
# must be found there: the checks only cover the fields they can find.
FIELDS_READ_BACK = {
    "text": {
        "personal_info.name",
        "personal_info.label",
        "personal_info.summary",
        "personal_info.location.city",
        "quote",
        "institutions[0].name",
        "work[0].position",
        "work[0].department",
        "work[0].roles[1]",
        "work[0].highlights[0]",
        "work[0].projects[0].achievements[0]",
        "work[0].projects[0].achievements[2]",
        "work[0].projects[0].description_label",
        "work[0].projects[1].goal",
        "work[0].projects[0].keywords[0]",
        "work[1].summary",
        "work[2].projects[0].name",
        "publications[0].name",
        "publications[0].publisher",
        "patents[0].title",
        "skills[0].name",
        "skills[0].skills[1].keywords[0]",
        "education[0].study_type",
        "certificates[0].name",
        "certificates[0].date",
        "leadership[0].items[0].description",
        "languages[0].fluency",
        "book_reviews[0].author",
        "projects[0].url",
        "conferences[0].name",
        "memberships[1].organization",
        "interests[0].keywords[0]",
    },
    "tab title": {"personal_info.name"},
    "attribute values": {
        "personal_info.name",
        "personal_info.label",
        "personal_info.summary",
        "personal_info.profiles[0].url",
        "personal_info.profiles[2].url",
        "projects[0].url",
    },
    "structured data": {
        "personal_info.name",
        "personal_info.label",
        "personal_info.summary",
        "personal_info.profiles[1].url",
        "institutions[1].name",
        "skills[0].skills[0].keywords[1]",
        "languages[0].language",
    },
}


class TestHostileText:
    """Whatever a value holds, the browser takes it for text and never for markup.

    Every free-text field holds the hostile text at once. The release tag
    takes it too: the one value that reaches the page from outside the data.
    """

    @pytest.fixture(params=PAGE_VARIANTS)
    def pages(
        self, request, minimal_resume, minimal_semantics
    ) -> tuple[Page, Page, dict[str, str]]:
        """The hostile page, the same page holding plain text, each field's value."""
        variant = {"enrich": request.param == "enriched"}
        hostile, values = page_holding(
            HOSTILE_MARKUP, minimal_resume, minimal_semantics, **variant
        )
        plain, _ = page_holding("", minimal_resume, minimal_semantics, **variant)
        return hostile, plain, values

    @pytest.mark.parametrize("part", FIELDS_READ_BACK)
    def test_every_field_reads_as_written(self, part, pages):
        hostile, plain, values = pages
        misread = fields_not_printed_as_written(
            read_part(hostile, part), read_part(plain, part), values
        )
        assert misread == []

    @pytest.mark.parametrize("part", FIELDS_READ_BACK)
    def test_fields_from_across_the_page_can_be_read_back(self, part, pages):
        _, plain, values = pages
        found = fields_on_the_page(read_part(plain, part), values)
        assert FIELDS_READ_BACK[part] <= set(found)

    def test_hostile_text_adds_no_element_or_attribute(self, pages):
        hostile, plain, _ = pages
        assert hostile.misnested == ()
        assert outline(hostile) == outline(plain)

    def test_structured_data_block_holds_no_character_that_could_end_it(self, pages):
        # A browser ends the block at "</script" wherever it stands, inside a
        # JSON string too, and "<!--" changes where it looks for that end.
        hostile, _, _ = pages
        (block,) = script_blocks(hostile, json_ld=True)
        assert "<" not in block

    def test_release_tag_reads_as_written_in_the_head_and_the_footer(
        self, minimal_store
    ):
        page = parse_page(render_html(minimal_store, release_tag=HOSTILE_MARKUP))
        assert meta_content(page, "cv-release-tag") == HOSTILE_MARKUP
        assert f"Release {HOSTILE_MARKUP}" in text_inside(page, "footer")

    @pytest.mark.parametrize(
        ("name", "initials"),
        [
            pytest.param("<Ana> &Co", "<&", id="markup"),
            pytest.param("\"Ana\" 'Co'", "\"'", id="quotes"),
            pytest.param("#Ana %Co", "#%", id="url syntax"),
        ],
    )
    def test_icon_draws_the_initials_as_written(
        self, name, initials, minimal_resume, minimal_semantics
    ):
        personal_info = minimal_resume.personal_info.model_copy(update={"name": name})
        named = minimal_resume.model_copy(update={"personal_info": personal_info})
        page = parse_page(render_html(ResumeStore(named, minimal_semantics)))
        assert icon_text(page) == initials
