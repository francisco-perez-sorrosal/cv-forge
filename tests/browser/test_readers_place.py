"""Whatever makes the page taller or shorter, the reader keeps their place."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page

from tests.browser.reader import (
    change_look,
    click_where_it_is,
    come_to_rest,
    control,
    drift_of_reading_place,
    is_open,
    open_entries,
    press_key_on,
    press_tool,
    roof,
    room_for_entry,
    scroll_to,
    scroll_to_reading_line,
    scroll_y,
    top_of,
)
from tests.browser.views import (
    DESKTOP,
    TABLET,
    every_look,
    every_window,
)
from tests.support.html_page_data import LONG_PROJECT, LONG_ROLE

LEVELS = ("experience", LONG_ROLE, LONG_PROJECT)
# How far, in px, what was being read may move and still count as held.
HELD = 3


def drifts_through_three_looks(page: Page) -> list[tuple[str, float]]:
    return [drift_of_reading_place(page, lambda: change_look(page)) for _ in range(3)]


def moved(drifts: list[tuple[str, float]]) -> list[tuple[str, float]]:
    return [(what, drift) for what, drift in drifts if abs(drift) > HELD]


@every_window
@every_look
def test_changing_look_three_times_round_keeps_the_reading_place(visit, look, window):
    page = visit(look, window)
    open_entries(page, *LEVELS)
    scroll_to(page, f"#{LONG_PROJECT} > .entry-title", 200)

    drifts = drifts_through_three_looks(page)

    assert moved(drifts) == []


@every_window
@every_look
def test_open_all_keeps_the_reading_place(visit, look, window):
    page = visit(look, window)
    scroll_to_reading_line(page, "#skills > .entry-title")
    assert scroll_y(page) > 0

    drift = drift_of_reading_place(page, lambda: press_tool(page, "open-all"))

    assert moved([drift]) == []


@every_window
@every_look
def test_close_all_keeps_the_reading_place(visit, look, window):
    page = visit(look, window)
    press_tool(page, "open-all")
    scroll_to_reading_line(page, "#skills > .entry-title")

    drift = drift_of_reading_place(page, lambda: press_tool(page, "close-all"))

    assert moved([drift]) == []


@pytest.mark.parametrize("entry_id", LEVELS, ids=["section", "role", "project"])
@every_window
@every_look
def test_a_control_stays_under_the_hand_when_it_closes(visit, look, window, entry_id):
    page = visit(look, window)
    open_entries(page, *LEVELS)
    # The entry's head is well clear of the trail. A closed tile is narrower, so
    # its face is taller: a head that holding the control would push under the
    # trail is brought back down instead, and the control with it.
    scroll_to(page, f"#{entry_id}", roof(page) + 150)
    before = top_of(page, control(entry_id))
    assert before < window.height, "the control is below the window"

    click_where_it_is(page, control(entry_id))
    come_to_rest(page)

    assert not is_open(page, entry_id)
    assert abs(top_of(page, control(entry_id)) - before) <= HELD


# --- A tile opened with the pointer, in the look whose tiles sit in rows ---


@pytest.mark.parametrize("sits", ["high", "low"])
@pytest.mark.parametrize("tile", ["skills", "courses", "interests"])
@pytest.mark.parametrize("window", [DESKTOP, TABLET], ids=lambda w: w.name)
def test_a_tile_that_is_not_first_in_its_row_stays_under_the_pointer(
    visit, window, tile, sits
):
    page = visit("squares", window)
    scroll_to(page, f"#{tile}", {"high": 250, "low": window.height - 60}[sits])
    box = page.locator(f"#{tile}").bounding_box()
    assert box["x"] > page.locator("#profile").bounding_box()["x"] + 1, "first in row"
    spot = {
        "x": box["x"] + box["width"] / 2,
        "y": min(box["y"] + box["height"] / 2, window.height - 20),
    }

    page.mouse.click(spot["x"], spot["y"])
    come_to_rest(page)

    assert is_open(page, tile)
    assert (
        page.evaluate(
            "p => document.elementFromPoint(p.x, p.y)?.closest('[data-level=\"1\"]')?.id",
            spot,
        )
        == tile
    )


# --- A tile opened and closed from the keyboard ---


def _fault(page: Page, tile: str, step: str, *, should_be_open: bool) -> list[str]:
    """What is wrong with where the tile has ended up, if anything."""
    room = room_for_entry(page, tile)
    faults = []
    if is_open(page, tile) is not should_be_open:
        faults.append(f"{tile} {step}: open is {not should_be_open}")
    if not room["below"] - 2 <= room["top"] < room["above"]:
        faults.append(
            f"{tile} {step}: top {room['top']:.0f}, window shows "
            f"{room['below']:.0f} to {room['above']:.0f}"
        )
    return faults


def faults_after_keyboard_use(page: Page) -> list[str]:
    """Open and close every tile by key, both ways a reader closes one."""
    tiles = page.eval_on_selector_all(
        ".overview > .entry", "found => found.map((el) => el.id)"
    )
    faults = []
    for tile in tiles:
        page.eval_on_selector(
            f"#{tile}",
            "el => el.scrollIntoView({ behavior: 'instant', block: 'center' })",
        )
        press_key_on(page, control(tile))
        faults += _fault(page, tile, "opened", should_be_open=True)
        # The reader reads to the end of the panel, then closes it from the trail.
        page.eval_on_selector(
            f"#{tile}",
            "el => el.scrollIntoView({ behavior: 'instant', block: 'end' })",
        )
        come_to_rest(page)
        press_key_on(page, ".trail-path li:last-child button")
        faults += _fault(page, tile, "closed from the trail", should_be_open=False)
        press_key_on(page, control(tile))
        press_key_on(page, control(tile))
        faults += _fault(page, tile, "closed from its control", should_be_open=False)
    return faults


@pytest.mark.parametrize("reduced_motion", ["no-preference", "reduce"])
@every_window
@every_look
def test_a_tile_used_from_the_keyboard_stays_in_sight_below_the_trail(
    visit, look, window, reduced_motion
):
    page = visit(look, window, reduced_motion=reduced_motion)

    faults = faults_after_keyboard_use(page)

    assert faults == []
