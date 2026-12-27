"""A panel opens and closes with a morph, which must not hold the page."""

from __future__ import annotations

import pytest
from playwright.sync_api import CDPSession, Page

from tests.browser.reader import (
    come_to_rest,
    control,
    is_open,
    open_entries,
)
from tests.browser.views import every_look, every_window
from tests.support.html_page_data import LONG_PROJECT, LONG_ROLE

LEVELS = ("experience", LONG_ROLE, LONG_PROJECT)

# The most layouts and style recalculations one click may cost, per look.
#
# Measured over three levels, both ways, at three window sizes: the plan set
# peaks at 29 layouts and 62 recalculations, opening the section of roles,
# where it inks one measure per dated role. The other looks peak at 8 and 16.
# The morph these bounds keep from coming back cost about 110 and 137.
MOST_PER_CLICK = {
    "markup": {"LayoutCount": 20, "RecalcStyleCount": 40},
    "blueprint": {"LayoutCount": 45, "RecalcStyleCount": 95},
    "squares": {"LayoutCount": 20, "RecalcStyleCount": 40},
}

# Clicks the control from inside the page, so that what the click started can
# be seen before any of it has played.
_CLICK_AND_LOOK = """(summary) => {
  summary.click();
  return {
    open: summary.parentElement.open,
    animations: document.getAnimations()
      .filter((a) => a.effect?.target?.classList.contains('entry')).length,
    morphing: document.querySelectorAll('[data-morphing]').length,
    styles: [...document.querySelectorAll('.entry')]
      .map((entry) => `${entry.id}: ${entry.getAttribute('style')}`),
  };
}"""
_ENTRY_STYLES = """() => [...document.querySelectorAll('.entry')]
  .map((entry) => `${entry.id}: ${entry.getAttribute('style')}`)"""
_ENTRY_ANIMATIONS = """() => document.getAnimations()
  .filter((a) => a.effect?.target?.classList.contains('entry')).length"""


def click_and_look(page: Page, entry_id: str) -> dict:
    return page.eval_on_selector(control(entry_id), _CLICK_AND_LOOK)


def styles_changed_by_clicks(page: Page) -> set[str]:
    """Open three levels and close them, noting any new `style` on an entry."""
    before = set(page.evaluate(_ENTRY_STYLES))
    changed = set()
    for entry_id in (*LEVELS, *reversed(LEVELS)):
        changed |= set(click_and_look(page, entry_id)["styles"]) - before
        come_to_rest(page)
        changed |= set(page.evaluate(_ENTRY_STYLES)) - before
    return changed


def rendering_work(session: CDPSession) -> dict[str, int]:
    metrics = session.send("Performance.getMetrics")["metrics"]
    return {
        metric["name"]: metric["value"]
        for metric in metrics
        if metric["name"] in ("LayoutCount", "RecalcStyleCount")
    }


def work_of_a_click(page: Page, entry_id: str) -> dict[str, int]:
    """Layouts and recalculations from a real click until its handler is done."""
    page.eval_on_selector(
        control(entry_id),
        "el => el.scrollIntoView({ block: 'center', behavior: 'instant' })",
    )
    come_to_rest(page)
    box = page.locator(control(entry_id)).bounding_box()
    point = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(*point)
    come_to_rest(page)
    session = page.context.new_cdp_session(page)
    session.send("Performance.enable")
    before = rendering_work(session)
    page.mouse.click(*point)
    after = rendering_work(session)
    come_to_rest(page)
    return {name: after[name] - before[name] for name in before}


@pytest.mark.parametrize(
    ("already_open", "ends_open"),
    [((), True), (("experience",), False)],
    ids=["open", "close"],
)
@every_window
@every_look
def test_a_click_starts_a_morph_that_ends(visit, look, window, already_open, ends_open):
    page = visit(look, window)
    open_entries(page, *already_open)

    at_once = click_and_look(page, "experience")
    come_to_rest(page)

    assert at_once["animations"] > 0
    assert at_once["morphing"] == 1
    assert page.evaluate(_ENTRY_ANIMATIONS) == 0
    assert page.locator("[data-morphing]").count() == 0
    assert is_open(page, "experience") is ends_open


@every_window
@every_look
def test_no_entry_gains_a_style_attribute(visit, look, window):
    page = visit(look, window)

    changed = styles_changed_by_clicks(page)

    assert changed == set()


@pytest.mark.parametrize("closing", [False, True], ids=["open", "close"])
@pytest.mark.parametrize("level", [0, 1, 2], ids=["section", "role", "project"])
@every_window
@every_look
def test_a_click_costs_a_handful_of_layouts(visit, look, window, level, closing):
    page = visit(look, window)
    # Everything around the entry is open, and the entry itself when it closes.
    open_entries(page, *LEVELS[: level + closing])

    work = work_of_a_click(page, LEVELS[level])

    assert is_open(page, LEVELS[level]) is not closing
    assert 0 < work["LayoutCount"] <= MOST_PER_CLICK[look]["LayoutCount"], work
    assert work["RecalcStyleCount"] <= MOST_PER_CLICK[look]["RecalcStyleCount"], work


@every_look
def test_with_less_motion_asked_for_panels_change_at_once(visit, look):
    page = visit(look, reduced_motion="reduce")

    opened = click_and_look(page, "experience")
    closed = click_and_look(page, "experience")

    assert (opened["open"], opened["animations"], opened["morphing"]) == (True, 0, 0)
    assert (closed["open"], closed["animations"], closed["morphing"]) == (False, 0, 0)
    assert page.evaluate("() => document.getAnimations().length") == 0


@every_look
def test_motion_on_in_the_address_overrides_the_wish_for_less(visit, look):
    page = visit(look, reduced_motion="reduce", query="motion=on")

    at_once = click_and_look(page, "experience")

    assert at_once["animations"] > 0
