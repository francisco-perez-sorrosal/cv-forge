"""The address bar as a link to what the reader has open."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.browser.reader import (
    change_look,
    click_control,
    come_to_rest,
    marked,
    open_entries,
    open_states,
    press_key_on,
    scroll_y,
    sideways_overflow,
    top_of,
)
from tests.browser.views import every_look, every_window
from tests.support.html_page_data import LONG_PROJECT, LONG_ROLE

LEVELS = ("experience", LONG_ROLE, LONG_PROJECT)
# A landed entry starts in the window, no further down than the trail reaches.
LANDING = 200


def address_fragment(page: Page) -> str:
    return page.evaluate("() => location.hash")


def reload(page: Page) -> None:
    page.reload()
    come_to_rest(page)


@pytest.mark.parametrize("level", [0, 1, 2], ids=["section", "role", "project"])
@every_look
def test_opening_an_entry_writes_its_id_to_the_address(visit, look, level):
    page = visit(look)

    open_entries(page, *LEVELS[: level + 1])

    assert address_fragment(page) == f"#{LEVELS[level]}"


@pytest.mark.parametrize(
    ("closed", "fragment"),
    [
        ((LONG_PROJECT,), f"#{LONG_ROLE}"),
        ((LONG_PROJECT, LONG_ROLE), "#experience"),
        ((LONG_PROJECT, LONG_ROLE, "experience"), ""),
    ],
    ids=["project", "role", "section"],
)
@every_look
def test_closing_writes_what_the_trail_then_shows(visit, look, closed, fragment):
    page = visit(look)
    open_entries(page, *LEVELS)

    open_entries(page, *closed)

    assert address_fragment(page) == fragment
    links = page.locator(".trail-path a")
    expect(links).to_have_count(3 - len(closed))


@every_look
def test_changing_the_look_leaves_the_address_and_what_is_open_alone(visit, look):
    page = visit(look)
    open_entries(page, *LEVELS)

    change_look(page)

    assert address_fragment(page) == f"#{LONG_PROJECT}"
    assert open_states(page, *LEVELS) == [True, True, True]


@every_window
@every_look
def test_an_address_naming_a_project_opens_its_lineage_and_lands_on_it(
    visit, look, window
):
    page = visit(look, window, at=LONG_PROJECT)

    assert open_states(page, *LEVELS) == [True, True, True]
    assert marked(page) == [LONG_PROJECT]
    assert 0 <= top_of(page, f"#{LONG_PROJECT}") <= LANDING


@every_window
@every_look
def test_a_reload_lands_on_the_entry_in_the_address_again(visit, look, window):
    page = visit(look, window, at=LONG_PROJECT)
    # The reader has scrolled far away before reloading.
    page.evaluate("() => window.scrollTo({ top: 1e6, behavior: 'instant' })")
    come_to_rest(page)

    reload(page)

    assert open_states(page, *LEVELS) == [True, True, True]
    assert 0 <= top_of(page, f"#{LONG_PROJECT}") <= LANDING


@every_look
def test_an_address_set_by_hand_into_a_closed_section_keeps_its_mark(visit, look):
    page = visit(look)

    page.evaluate("() => { location.hash = '#publications'; }")
    come_to_rest(page)

    assert address_fragment(page) == "#publications"
    assert marked(page) == ["publications"]
    assert open_states(page, "research") == [True]
    assert 0 <= top_of(page, "#publications") < 300


@every_window
@every_look
def test_the_name_link_goes_to_the_very_top_and_marks_nothing(visit, look, window):
    page = visit(look, window, at=LONG_PROJECT)
    assert scroll_y(page) > 0 and marked(page)

    # On a phone the name has left with the page, so no pointer can reach it.
    page.eval_on_selector(".trail-home", "link => link.click()")
    come_to_rest(page)

    assert scroll_y(page) == 0
    assert marked(page) == []


@every_window
@every_look
def test_the_skip_link_marks_nothing(visit, look, window):
    page = visit(look, window, at=LONG_PROJECT)
    assert marked(page)

    press_key_on(page, ".skip-link")

    assert marked(page) == []
    assert sideways_overflow(page) <= 0


@every_look
def test_inside_a_frame_made_from_a_string_a_link_stays_in_the_document(visit, look):
    page = visit(look)
    page.goto(page.url.split("?")[0] + "host.html")
    page.evaluate(
        """async () => {
          const markup = await (await fetch('./')).text();
          const frame = document.querySelector('iframe');
          await new Promise((loaded) => { frame.onload = loaded; frame.srcdoc = markup; });
          frame.contentWindow.sameDocument = true;
        }"""
    )
    frame = page.frames[1]

    frame.locator('.trail-index a[href="#research"]').click()

    expect(frame.locator("#research > details")).to_have_attribute("open", "")
    assert frame.url == "about:srcdoc"
    assert frame.evaluate("() => window.sameDocument")


@every_look
def test_a_key_figure_link_opens_the_section_it_comes_from(visit, look):
    page = visit(look)

    page.locator('.key-figures a[href="#publications"]').first.click()
    come_to_rest(page)

    assert open_states(page, "research") == [True]


@every_look
def test_a_link_to_the_entry_already_in_the_address_reveals_it_again(visit, look):
    page = visit(look)
    page.locator('.key-figures a[href="#publications"]').first.click()
    come_to_rest(page)
    click_control(page, "research")

    page.locator('.key-figures a[href="#publications"]').first.click()
    come_to_rest(page)

    assert open_states(page, "research") == [True]
