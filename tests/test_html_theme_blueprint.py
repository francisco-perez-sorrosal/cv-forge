"""Tests for what the "blueprint" look adds to the page: the plan set.

The theme draws from hooks the shared markup states. These tests hold the
places where its stylesheet and its effects lean on that markup, and on
each other, so a change on one side cannot silently strand the other.

Read as text, like every script and stylesheet of the page: whether a line
draws, a marker lands or a panel morphs needs a browser.
"""

from __future__ import annotations

import re

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.render.environment import TEMPLATES_DIR
from cv_forge.render.renderers import render_html
from tests.support.html_page import (
    entries,
    links_within,
    matching,
    not_among,
    parse_page,
    stylesheet,
)
from tests.support.html_styles import declarations, screen_rules, theme_scope

THEME = "blueprint"
SCOPE = theme_scope(THEME)
# Custom properties the markup states on an element, which the effects read
# to place a mark on a scale.
PLACES_READ = ("--from", "--to", "--share", "--at")
# Lists whose rows carry a measure, which a caption in the panel explains.
MEASURED_LISTS = ("roles", "publications", "degrees")
# Color tokens the lines and marks are inked with. Where the system sets the
# colors each must name one of its own, or the mark is drawn in a color the
# reader did not choose.
INKS = (
    "ground",
    "ink",
    "ink-soft",
    "line",
    "hair",
    "faint",
    "accent",
    "mark",
    "on-mark",
)
SYSTEM_COLORS = ("Canvas", "CanvasText", "Highlight", "HighlightText")


def theme_styles() -> str:
    return (TEMPLATES_DIR / f"_theme_{THEME}.css.j2").read_text()


def theme_effects() -> str:
    return (TEMPLATES_DIR / f"_theme_{THEME}.js.j2").read_text()


def theme_rules(selector: str) -> list[str]:
    """The declarations of every rule of the theme whose selector is *selector*."""
    return [
        body
        for found, body in screen_rules(theme_styles())
        if found == f"{SCOPE} {selector}"
    ]


def media_block(styles: str, condition: str) -> str:
    """What the ``@media`` block of *styles* that states *condition* holds."""
    opening = f"@media {condition} {{"
    start = styles.index(opening) + len(opening)
    depth, position = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(styles[position], 0)
        position += 1
    return styles[start : position - 1]


def classes_drawn(effects: str) -> list[str]:
    """Class names the effects give to the elements they add to the page."""
    return sorted(set(re.findall(r"""['"=](bp-[a-z]+)""", effects)))


def classes_styled(styles: str) -> list[str]:
    """Class names of drawn elements the stylesheet has a rule for."""
    return sorted(set(re.findall(r"\.(bp-[a-z]+)", styles)))


class TestSheetIndex:
    def test_every_sheet_is_dotted_in_the_index_when_open(self, page):
        sheets = [entry.attributes["id"] for entry in entries(page, level=1)]
        dotted = re.findall(
            r':has\(#([\w-]+) > \[open\]\) \[href="#\1"\]', stylesheet(page)
        )
        assert sheets, "expected the page to hold sheets"
        assert not_among(sheets, dotted) == []

    def test_index_lists_each_sheet_under_the_number_its_marker_shows(self, page):
        listed = [
            link.attributes["data-ref"] for link in links_within(page, ".trail-index")
        ]
        marked = [entry.attributes["data-ref"] for entry in entries(page, level=1)]
        assert listed == marked

    def test_sheets_are_numbered_by_their_place_in_the_set(self, page):
        # A detail's marker names its sheet with a CSS counter, which can only
        # count: it agrees with the markup while a sheet's number is its place.
        marked = [entry.attributes["data-ref"] for entry in entries(page, level=1)]
        assert marked == [f"{place:02d}" for place in range(1, len(marked) + 1)]

    def test_typeset_cv_is_lettered_as_a_line_of_the_index(self, page):
        offered = [
            link
            for link in links_within(page, ".trail")
            if link.attributes.get("class") == "trail-pdf"
        ]
        assert offered, "expected the trail to offer the PDF"
        assert theme_rules(".trail-pdf::before") != []

    def test_current_sheet_is_marked_without_a_wider_face(self):
        # A heavier weight is wider: a line of the index that wrapped while
        # its sheet was current would move every line under it.
        marking = [
            body
            for selector, body in screen_rules(theme_styles())
            if "[aria-current]" in selector
        ]
        assert marking, "expected the theme to mark the current sheet"
        assert [body for body in marking if "font-weight" in body] == []


class TestTitleBlock:
    def test_message_takes_no_room_among_the_controls(self):
        (message,) = theme_rules(".trail-status:not(:empty)")
        assert {("position", "absolute"), ("pointer-events", "none")} <= declarations(
            message
        )


class TestMeasures:
    @pytest.mark.parametrize("place", PLACES_READ)
    def test_effects_read_a_place_the_markup_states(self, page, place):
        stated = [
            element
            for element in page.elements
            if f"{place}:" in element.attributes.get("style", "")
        ]
        assert f"'{place}'" in theme_effects()
        assert stated, f"expected the page to state {place} on an element"

    def test_every_mark_the_effects_draw_has_its_style(self):
        assert classes_drawn(theme_effects()) == classes_styled(theme_styles())

    def test_effects_read_the_cut_the_markup_states_on_an_early_degree(
        self, minimal_resume, minimal_semantics
    ):
        early = minimal_resume.education[0].model_copy(update={"start_date": "1990"})
        resume = minimal_resume.model_copy(update={"education": [early]})
        page = parse_page(render_html(ResumeStore(resume, minimal_semantics)))
        (degree,) = matching(page, ".degree")
        assert "--cut-start:" in degree.attributes["style"]
        assert "'--cut-start'" in theme_effects()

    @pytest.mark.parametrize("measured", MEASURED_LISTS)
    def test_every_measured_list_says_what_its_lines_measure(self, page, measured):
        captions = [
            body
            for selector, body in screen_rules(stylesheet(page))
            if selector == f"{SCOPE} .{measured}::before"
        ]
        assert [body for body in captions if "Each line measures" in body] != []

    def test_source_of_a_paper_is_a_line_whose_link_the_theme_sets(self, page):
        assert links_within(page, ".publication-source") != []
        assert ".publication-source a" in theme_styles()


class TestSheetLayout:
    def test_every_width_sets_its_layout_on_the_body(self):
        # The root rule is where the color tokens are read from, and the
        # token tests expect to find exactly one of it.
        sized = [
            selector
            for selector, body in screen_rules(theme_styles())
            if "--pad:" in body
        ]
        assert sized == [f"{SCOPE} body"] * 3

    def test_head_margin_gives_way_at_the_height_the_rail_does(self):
        # The rail and the drawing share a head margin, which a short window
        # takes back: it is all gone at the height under which the rail goes.
        (rail_goes,) = re.findall(
            r"@media \(max-width: \d+px\), not all and \(min-height: (\d+px)\)",
            theme_styles(),
        )
        (margin_gone,) = re.findall(
            r"--top: clamp\(\d+px, 100vh - (\d+px), \d+px\)", theme_styles()
        )
        assert margin_gone == rail_goes


class TestForcedColors:
    @pytest.mark.parametrize("ink", INKS)
    def test_every_ink_is_one_of_the_systems_where_it_sets_the_colors(self, ink):
        forced = screen_rules(media_block(theme_styles(), "(forced-colors: active)"))
        (tokens,) = [body for selector, body in forced if selector == f"{SCOPE} body"]
        assert dict(declarations(tokens))[f"--{ink}"] in SYSTEM_COLORS
