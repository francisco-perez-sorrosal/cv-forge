"""Tests for the text the HTML page words itself.

Periods, sentences, the labels of the panels a reader opens, and the figures
marked inside outcomes.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from cv_forge.models.resume import EntryId, Project
from cv_forge.render.html_text import (
    html_period,
    mark_figures,
    panel_label,
    project_label,
    sentences,
)
from tests.support.html_page import parse_page, text_inside, texts_within
from tests.support.html_page_data import HOSTILE_MARKUP

EN_DASH = "\u2013"

DESCRIBED_PROJECT = Project(
    id=EntryId("proj-described"),
    name="Described",
    goal="Rank widgets.",
    description="Learns to rank.",
    keywords=["ranking"],
)
BARE_PROJECT = Project(id=EntryId("proj-bare"), name="Bare")


class TestPeriod:
    @pytest.mark.parametrize(
        ("start", "end", "expected"),
        [
            ("2021", "2023", f"2021{EN_DASH}2023"),
            ("2022-06", "2022-12", f"Jun{EN_DASH}Dec 2022"),
            ("2021-11", "2022-02", f"Nov 2021{EN_DASH}Feb 2022"),
            ("2022-06", "2023", f"Jun 2022{EN_DASH}2023"),
            ("1999", "1999", "1999"),
            ("2022-06", "2022-06", "Jun 2022"),
            ("2025", "", f"2025{EN_DASH}Present"),
            ("2025-03", "", f"Mar 2025{EN_DASH}Present"),
            ("", "", ""),
        ],
    )
    def test_formats_a_date_range_for_readers(self, start, end, expected):
        entry = SimpleNamespace(start_date=start, end_date=end)
        assert html_period(entry) == expected


class TestSentences:
    @pytest.mark.parametrize(
        ("fragments", "expected"),
        [
            (["Led a team.", "Built a pipeline."], "Led a team. Built a pipeline."),
            (["Led a team", "Built a pipeline"], "Led a team. Built a pipeline."),
            (["Shipped it!", "Did it work?"], "Shipped it! Did it work?"),
            (["  Padded.  "], "Padded."),
            ([], ""),
        ],
    )
    def test_ends_each_fragment_with_one_full_stop(self, fragments, expected):
        assert sentences(fragments) == expected


class TestRolePanelLabel:
    @pytest.mark.parametrize(
        ("projects", "outcomes_inside", "expected"),
        [
            pytest.param(
                [DESCRIBED_PROJECT, BARE_PROJECT],
                0,
                "2 projects: goals, descriptions, stack",
                id="no outcome inside",
            ),
            pytest.param(
                [DESCRIBED_PROJECT, BARE_PROJECT],
                1,
                "2 projects: 1 more outcome, goals, descriptions, stack",
                id="one outcome inside",
            ),
            pytest.param(
                [DESCRIBED_PROJECT, BARE_PROJECT],
                4,
                "2 projects: 4 more outcomes, goals, descriptions, stack",
                id="several outcomes inside",
            ),
            pytest.param(
                [BARE_PROJECT], 2, "1 project: 2 more outcomes", id="outcomes only"
            ),
            pytest.param([BARE_PROJECT], 0, "1 project", id="names only"),
        ],
    )
    def test_says_how_much_the_panel_holds_and_of_what(
        self, projects, outcomes_inside, expected
    ):
        assert panel_label(projects, outcomes_inside) == expected


class TestProjectPanelLabel:
    @pytest.mark.parametrize(
        ("project", "outcomes_inside", "expected"),
        [
            pytest.param(
                DESCRIBED_PROJECT, 2, "goal, description, 2 outcomes, stack", id="all"
            ),
            pytest.param(
                DESCRIBED_PROJECT,
                1,
                "goal, description, 1 outcome, stack",
                id="one outcome",
            ),
            pytest.param(
                DESCRIBED_PROJECT, 0, "goal, description, stack", id="no outcome"
            ),
            pytest.param(BARE_PROJECT, 1, "1 outcome", id="outcome only"),
            pytest.param(BARE_PROJECT, 0, "", id="nothing to open"),
        ],
    )
    def test_names_what_the_project_panel_holds(
        self, project, outcomes_inside, expected
    ):
        assert project_label(project, outcomes_inside) == expected


def marked(text: str) -> list[str]:
    """The figures `mark_figures` wraps in *text*, as a reader sees them."""
    return texts_within(parse_page(f"<body>{mark_figures(text)}</body>"), ".figure")


class TestFigureMarking:
    @pytest.mark.parametrize(
        ("text", "figures"),
        [
            pytest.param("Cut build time by 40%.", ["40%"], id="percentage"),
            pytest.param("Adopted by 12 teams.", ["12"], id="count"),
            pytest.param(
                "Up 22.23% and 16.11% overall.", ["22.23%", "16.11%"], id="two"
            ),
            pytest.param("Improved by 3.1-5.9%.", ["3.1-5.9%"], id="range"),
            pytest.param(
                "From \u2248 30 models to just 4, in all.",
                ["\u2248 30", "4"],
                id="approximate, then bare",
            ),
            pytest.param(
                "Better metrics (+10% over baseline).", ["+10%"], id="signed, bracketed"
            ),
            pytest.param("LoC \u2248 20,000.", ["\u2248 20,000"], id="thousands"),
            pytest.param("Twice as fast: 2x.", ["2x"], id="multiplier"),
            pytest.param("A solution with Llama 2 to fix labels.", [], id="in a name"),
            pytest.param("Published at ACL 2019.", [], id="year"),
            pytest.param("In 2019 it shipped.", [], id="year after a plain word"),
            pytest.param("A classifier using T5 on k8s.", [], id="inside a word"),
            pytest.param("Calls alert(1) twice.", [], id="bare, bracketed"),
            pytest.param("No number here.", [], id="none"),
        ],
    )
    def test_wraps_the_numbers_a_reader_would_quote(self, text, figures):
        assert marked(text) == figures

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param("Raised precision & recall by 5%.", id="ampersand"),
            pytest.param("<b>12</b> teams & 'more' \"than\" 40%", id="markup"),
            pytest.param(HOSTILE_MARKUP, id="hostile"),
        ],
    )
    def test_marked_text_reads_as_written(self, text):
        page = parse_page(f"<body><p>{mark_figures(text)}</p></body>")
        assert text_inside(page, "p") == " ".join(text.split())

    def test_marking_adds_no_element_but_the_figure(self):
        marked_up = mark_figures(f"{HOSTILE_MARKUP} 40%")
        page = parse_page(f"<body><p>{marked_up}</p></body>")
        assert [e.tag for e in page.elements] == ["body", "p", "span"]
