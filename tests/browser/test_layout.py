"""The page fits its window and reads in the order it is written."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page

from tests.browser.reader import open_entries, press_tool, sideways_overflow
from tests.browser.views import Window, every_look, every_window
from tests.support.html_page_data import LONG_PROJECT, LONG_ROLE

WIDTHS = (320, 390, 768, 1024, 1440, 1920)


def as_closed(page: Page) -> None:
    """The page as it arrives."""


def with_three_levels_open(page: Page) -> None:
    open_entries(page, "experience", LONG_ROLE, LONG_PROJECT)


def with_everything_open(page: Page) -> None:
    press_tool(page, "open-all")


STATES = pytest.mark.parametrize(
    "arrange",
    [as_closed, with_three_levels_open, with_everything_open],
    ids=["closed", "three-open", "all-open"],
)

# Tile ids as the eye meets them: rows from the top, each from the left.
_READING_ORDER = """() => {
  const tiles = [...document.querySelectorAll('.overview > .entry')].map((el) => {
    const box = el.getBoundingClientRect();
    return { id: el.id, top: box.top, bottom: box.bottom, left: box.left };
  });
  const rows = [];
  for (const tile of [...tiles].sort((a, b) => a.top - b.top)) {
    const row = rows.find((r) => tile.top < r.bottom - 8 && Math.abs(tile.top - r.top) < 40);
    if (row) { row.tiles.push(tile); row.bottom = Math.max(row.bottom, tile.bottom); }
    else rows.push({ top: tile.top, bottom: tile.bottom, tiles: [tile] });
  }
  return rows.flatMap((r) => r.tiles.sort((a, b) => a.left - b.left).map((t) => t.id));
}"""


def document_order(page: Page) -> list[str]:
    return page.eval_on_selector_all(
        ".overview > .entry", "found => found.map((el) => el.id)"
    )


@STATES
@pytest.mark.parametrize("width", WIDTHS)
@every_look
def test_the_page_never_scrolls_sideways(visit, look, width, arrange):
    page = visit(look, Window(f"{width}px", width, 900), reduced_motion="reduce")

    arrange(page)

    assert sideways_overflow(page) <= 0


@STATES
@every_window
@every_look
def test_tiles_read_in_document_order(visit, look, window, arrange):
    page = visit(look, window, reduced_motion="reduce")

    arrange(page)

    assert page.evaluate(_READING_ORDER) == document_order(page)
