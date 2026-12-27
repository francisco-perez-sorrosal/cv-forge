"""Three levels of disclosure, and the trail's account of what is open."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.browser.reader import (
    click_control,
    click_where_it_is,
    come_to_rest,
    control,
    open_entries,
    open_states,
    panel_counts,
    press_key_on,
    press_tool,
    trail_path,
)
from tests.browser.views import every_look, every_window
from tests.support.html_page_data import LONG_PROJECT, LONG_ROLE

LEVELS = ("experience", LONG_ROLE, LONG_PROJECT)
LEVEL_IDS = ["section", "role", "project"]
PATH = [
    "Experience",
    "Principal Machine Learning Engineer, Search Quality and Ranking Infrastructure",
    "Cross-Lingual Widget Reconciliation and Training Pipeline",
]
# Which of the three are open once the one at this level has been closed.
ONE_CLOSED = [[False, True, True], [True, False, True], [True, True, False]]


@every_window
@every_look
def test_three_levels_open_by_mouse(visit, look, window):
    page = visit(look, window)

    open_entries(page, *LEVELS)

    assert open_states(page, *LEVELS) == [True, True, True]
    expect(page.locator(f"#{LONG_PROJECT} .spec")).to_be_visible()


def scroll_path_to(page: Page, mark: str) -> None:
    """Where the path is one line that scrolls sideways, bring a mark into it."""
    page.eval_on_selector(
        mark,
        """(mark) => {
          const path = mark.closest('.trail-path');
          const box = mark.getBoundingClientRect();
          const frame = path.getBoundingClientRect();
          path.scrollLeft += box.left + box.width / 2 - (frame.left + frame.width / 2);
        }""",
    )


@pytest.mark.parametrize("key", ["Enter", "Space"])
@every_look
def test_a_key_on_a_control_opens_its_entry(visit, look, key):
    page = visit(look)
    press_key_on(page, control("experience"), key)

    press_key_on(page, control(LONG_ROLE), key)

    assert open_states(page, "experience", LONG_ROLE) == [True, True]


@every_window
@every_look
def test_the_trail_names_the_lineage_of_what_is_open(visit, look, window):
    page = visit(look, window)

    open_entries(page, *LEVELS)

    assert trail_path(page) == PATH


@pytest.mark.parametrize("level", [0, 1, 2], ids=LEVEL_IDS)
@every_window
@every_look
def test_a_close_mark_in_the_trail_closes_its_level_alone(visit, look, window, level):
    page = visit(look, window)
    open_entries(page, *LEVELS)

    mark = f".trail-path li:nth-child({level + 1}) button"
    scroll_path_to(page, mark)

    # Wherever the mouse lands, so a mark lying under another button is caught.
    click_where_it_is(page, mark)
    come_to_rest(page)

    assert open_states(page, *LEVELS) == ONE_CLOSED[level]
    assert panel_counts(page)["open"] == 2


@every_look
def test_the_count_is_of_panels_shown_open(visit, look):
    page = visit(look)

    open_entries(page, *LEVELS)

    expect(page.locator(".trail-count")).to_have_text("3 open")


@every_look
def test_panels_inside_a_closed_section_are_not_counted(visit, look):
    page = visit(look)
    open_entries(page, *LEVELS)

    click_control(page, "experience")

    expect(page.locator(".trail-count")).to_have_text("")
    expect(page.locator(".trail-path li")).to_have_count(0)


@every_look
def test_panels_left_open_are_counted_again_when_their_section_reopens(visit, look):
    page = visit(look)
    open_entries(page, *LEVELS)
    click_control(page, "experience")

    click_control(page, "experience")

    expect(page.locator(".trail-count")).to_have_text("3 open")


@pytest.mark.parametrize("level", [0, 1, 2], ids=LEVEL_IDS)
@every_look
def test_escape_closes_the_innermost_level_around_the_focus(visit, look, level):
    page = visit(look)
    open_entries(page, *LEVELS)

    press_key_on(page, control(LEVELS[level]), "Escape")

    assert open_states(page, *LEVELS) == ONE_CLOSED[level]
    expect(page.locator(control(LEVELS[level]))).to_be_focused()


@every_look
def test_escape_from_inside_a_panel_hands_the_focus_to_its_control(visit, look):
    page = visit(look)
    click_control(page, "research")

    press_key_on(page, "#publications a >> nth=0", "Escape")

    assert open_states(page, "research") == [False]
    expect(page.locator(control("research"))).to_be_focused()


@every_window
@every_look
def test_open_all_opens_every_panel(visit, look, window):
    page = visit(look, window)

    press_tool(page, "open-all")

    counts = panel_counts(page)
    assert counts["open"] == counts["panels"] > 0


@every_window
@every_look
def test_close_all_closes_every_panel(visit, look, window):
    page = visit(look, window)
    press_tool(page, "open-all")

    press_tool(page, "close-all")

    assert panel_counts(page)["open"] == 0
