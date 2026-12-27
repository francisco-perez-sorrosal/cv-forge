"""The page with no script, with none of its files, and from its own origin only."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.browser.reader import (
    change_look,
    click_control,
    come_to_rest,
    control,
    is_open,
    look_of,
    open_entries,
    press_key_on,
    press_tool,
)
from tests.browser.views import every_look
from tests.support.html_page_data import LONG_PROJECT, LONG_ROLE

LEVELS = ("experience", LONG_ROLE, LONG_PROJECT)


def panels_that_do_not_toggle(page: Page) -> list[str]:
    """Click every panel open, outer ones first, then shut, inner ones first."""
    entries = page.eval_on_selector_all(
        ".entry:has(> details)", "found => found.map((el) => el.id)"
    )
    stuck = []
    for entry_id in entries:
        page.locator(control(entry_id)).click()
        if not is_open(page, entry_id):
            stuck.append(f"{entry_id} did not open")
    for entry_id in reversed(entries):
        page.locator(control(entry_id)).click()
        if is_open(page, entry_id):
            stuck.append(f"{entry_id} did not close")
    return stuck


# --- Without script ---


@every_look
def test_without_script_the_default_look_shows(visit, look):
    page = visit(look, script=False)

    assert look_of(page) == "markup"


def test_without_script_the_tools_stay_hidden(visit):
    page = visit(script=False)

    expect(page.locator(".trail-tools")).to_be_hidden()


def test_without_script_every_panel_opens_and_closes(visit):
    page = visit(script=False, reduced_motion="reduce")

    stuck = panels_that_do_not_toggle(page)

    assert stuck == []


@pytest.mark.parametrize(
    ("link", "target"),
    [
        ('.trail-index a[href="#skills"]', "#skills"),
        ('.key-figures a[href="#publications"] >> nth=0', "#publications"),
    ],
    ids=["index", "key-figure-into-a-closed-section"],
)
def test_without_script_a_link_in_the_page_leads_to_its_target(visit, link, target):
    page = visit(script=False)

    page.locator(link).click()

    expect(page.locator(target)).to_be_in_viewport()


# --- Without the files the look would load ---


@every_look
def test_without_the_assets_no_library_is_loaded(visit, look):
    page = visit(look, assets=False)

    assert page.evaluate("() => [typeof window.gsap, typeof window.rough]") == [
        "undefined",
        "undefined",
    ]


@every_look
def test_without_the_assets_a_panel_still_morphs(visit, look):
    page = visit(look, assets=False)

    animations = page.eval_on_selector(
        control("experience"),
        "summary => { summary.click(); return document.getAnimations().length; }",
    )
    come_to_rest(page)

    assert animations > 0
    assert is_open(page, "experience")


@every_look
def test_without_the_assets_escape_still_closes(visit, look):
    page = visit(look, assets=False)
    open_entries(page, *LEVELS)

    press_key_on(page, control(LONG_PROJECT), "Escape")

    assert not is_open(page, LONG_PROJECT)
    assert is_open(page, LONG_ROLE)


# --- One origin ---


@every_look
def test_nothing_is_requested_from_another_origin(visit, site, look):
    page = visit(None, setup="Math.random = () => 0;")
    requested: list[str] = []
    page.context.on("request", lambda request: requested.append(request.url))
    page.goto(site.address(look, assets=True))
    come_to_rest(page)

    # A reader's whole tour: everything open, in every look.
    press_tool(page, "open-all")
    for _ in range(3):
        change_look(page)
    click_control(page, "experience")

    assert [url for url in requested if "/full/assets/" in url]
    assert [
        url for url in requested if not url.startswith((f"{site.origin}/", "data:"))
    ] == []
