"""The trail tells the reader where they are, and never gets in their way."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.browser.reader import (
    CLOCK_STOP,
    click_control,
    come_to_rest,
    open_entries,
    press_tool,
    roof,
    scroll_to,
    tool,
    top_of,
)
from tests.browser.views import Window, every_look, every_window
from tests.support.html_page_data import LONG_PROJECT, LONG_ROLE

# Every width from a small phone to a wide screen, in steps, with both sides of
# each width at which a look rearranges itself.
WIDTHS = sorted(
    {*range(320, 1921, 16), 1920}
    | {559, 560, 679, 680, 699, 700, 720, 721, 859, 860}
    | {899, 900, 999, 1000, 1099, 1100}
)
# What a heavily zoomed window amounts to.
ZOOMED = Window("zoomed", 320, 200)

# The pairs of the trail's parts whose visible boxes lie on one another. A part
# is only as large as the scrolling or clipping boxes around it let it show.
_CLASHES = """() => {
  const shown = (el) => {
    let { left, top, right, bottom } = el.getBoundingClientRect();
    for (let outer = el.parentElement; outer && outer !== document.body; outer = outer.parentElement) {
      const style = getComputedStyle(outer);
      if (style.overflowX === 'visible' && style.overflowY === 'visible') continue;
      const box = outer.getBoundingClientRect();
      left = Math.max(left, box.left); top = Math.max(top, box.top);
      right = Math.min(right, box.right); bottom = Math.min(bottom, box.bottom);
    }
    const name = el.getAttribute('aria-label') || el.textContent.trim().slice(0, 30) || el.className;
    return { name, left, top, right, bottom };
  };
  const parts = [...document.querySelectorAll(
    '.trail-home, .trail-pdf, .trail-index, .trail-path a, .trail-path button,' +
    ' .trail-count, .trail-status, .trail-tools > button')]
    .map(shown)
    .filter((box) => box.right - box.left > 1 && box.bottom - box.top > 1);
  return parts.flatMap((one, at) => parts.slice(at + 1)
    .filter((two) => Math.min(one.right, two.right) - Math.max(one.left, two.left) > 1 &&
      Math.min(one.bottom, two.bottom) - Math.max(one.top, two.top) > 1)
    .map((two) => `${one.name} / ${two.name}`));
}"""


def clashes_by_width(page: Page, widths: list[int]) -> dict[int, list[str]]:
    clashes = {}
    for width in widths:
        page.set_viewport_size({"width": width, "height": 900})
        come_to_rest(page)
        found = page.evaluate(_CLASHES)
        if found:
            clashes[width] = found
    return clashes


def current_index_links(page: Page):
    return page.locator(".trail-index a[aria-current]")


def index_links_outside_the_index(page: Page) -> list[str]:
    """Focus each link of the index and list those left partly out of it."""
    return page.evaluate(
        """() => {
          const index = document.querySelector('.trail-index');
          return [...index.querySelectorAll('a')].filter((link) => {
            link.focus();
            const frame = index.getBoundingClientRect();
            const box = link.getBoundingClientRect();
            return box.left < frame.left - 1 ||
              (box.right > frame.right + 1 && box.width <= frame.width);
          }).map((link) => link.textContent);
        }"""
    )


@every_window
@every_look
def test_the_path_names_the_open_section_under_the_trail(visit, look, window):
    page = visit(look, window)
    open_entries(page, "experience", "research")
    path = page.locator(".trail-path a")

    scroll_to(page, "#research", 20)
    expect(path).to_have_text(["Research and publications"])
    scroll_to(page, "#experience", 20)

    expect(path).to_have_text(["Experience"])


@every_window
@every_look
def test_the_path_is_empty_over_closed_sections(visit, look, window):
    page = visit(look, window)
    open_entries(page, "experience")

    scroll_to(page, "#skills", 20)

    expect(page.locator(".trail-path li")).to_have_count(0)


@pytest.mark.parametrize("section", ["experience", "research", "skills"])
@every_window
@every_look
def test_one_index_link_is_current_and_it_is_the_section_under_the_trail(
    visit, look, window, section
):
    page = visit(look, window)
    open_entries(page, section)

    scroll_to(page, f"#{section}", 20)

    expect(current_index_links(page)).to_have_count(1)
    expect(current_index_links(page)).to_have_attribute("href", f"#{section}")


@every_window
@every_look
def test_an_index_link_lands_its_section_just_under_the_trail(visit, look, window):
    page = visit(look, window)

    page.locator('.trail-index a[href="#research"]').click()
    come_to_rest(page)

    assert abs(top_of(page, "#research") - roof(page)) <= 8


@every_window
@every_look
def test_a_focused_index_link_is_inside_the_index(visit, look, window):
    page = visit(look, window)

    outside = index_links_outside_the_index(page)

    assert outside == []


@every_look
def test_a_status_message_leaves_after_four_seconds(visit, look):
    page = visit(look, clock=True)
    page.clock.pause_at(CLOCK_STOP)
    status = page.get_by_role("status")
    page.locator(tool("open-all")).click()
    expect(status).to_have_text("Everything is open")

    page.clock.run_for(3900)
    expect(status).to_have_text("Everything is open")
    page.clock.run_for(200)

    expect(status).to_have_text("")


@pytest.mark.parametrize("announcing", ["close-all", "open-all"], ids=["open", "close"])
@every_look
def test_a_status_message_leaves_when_the_reader_next_acts(visit, look, announcing):
    page = visit(look)
    press_tool(page, announcing)
    expect(page.get_by_role("status")).not_to_have_text("")

    click_control(page, "experience")

    expect(page.get_by_role("status")).to_have_text("")


@every_look
def test_no_part_of_the_trail_lies_on_another_at_any_width(visit, look):
    page = visit(look)
    open_entries(page, "experience", LONG_ROLE, LONG_PROJECT)

    clashes = clashes_by_width(page, WIDTHS)

    assert clashes == {}


@every_look
def test_a_very_short_window_does_not_keep_the_trail_on_screen(visit, look):
    page = visit(look, ZOOMED)
    expect(page.locator(".trail-index")).to_be_in_viewport()
    open_entries(page, "experience")

    page.evaluate("() => window.scrollBy({ top: 800, behavior: 'instant' })")
    come_to_rest(page)

    expect(page.locator(".trail")).not_to_be_in_viewport()
