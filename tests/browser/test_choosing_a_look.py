"""Which look a visitor gets, and how they change it."""

from __future__ import annotations

from itertools import pairwise

import pytest
from playwright.sync_api import Page, expect

from tests.browser.reader import (
    change_look,
    click_control,
    come_to_rest,
    is_open,
    look_of,
    open_entries,
    tool,
)
from tests.browser.views import LOOKS, every_look
from tests.support.html_page_data import LONG_PROJECT, LONG_ROLE

LOADS = 9
BLOCKED_STORAGE = """
Object.defineProperty(window, 'localStorage', {
  get() { throw new DOMException('blocked', 'SecurityError'); },
});
"""
# What each look draws into the page, and must take away with it.
DRAWINGS = {"markup": "[data-pen-mark]", "blueprint": "[class^='bp-']"}


def looks_over_reloads(page: Page, reloads: int) -> list[str]:
    looks = []
    for _ in range(reloads):
        page.reload()
        looks.append(look_of(page))
    return looks


def looks_of_one_visitor(page: Page, loads: int) -> list[str]:
    return [look_of(page), *looks_over_reloads(page, loads - 1)]


def looks_after_presses(page: Page, presses: int) -> list[str]:
    looks = [look_of(page)]
    for _ in range(presses):
        change_look(page)
        looks.append(look_of(page))
    return looks


@every_look
def test_the_theme_parameter_pins_the_look(visit, look):
    page = visit(look)

    assert looks_of_one_visitor(page, 4) == [look] * 4


def test_an_unknown_theme_parameter_still_gives_a_working_page(visit):
    page = visit("no-such-look")

    click_control(page, "experience")

    assert look_of(page) in LOOKS
    assert is_open(page, "experience")


def test_every_look_comes_up_before_one_repeats(visit):
    page = visit(None)

    seen = looks_of_one_visitor(page, LOADS)

    rounds = [set(seen[start : start + 3]) for start in range(0, LOADS, 3)]
    assert rounds == [set(LOOKS)] * 3, seen


def test_no_look_comes_twice_running(visit):
    page = visit(None)

    seen = looks_of_one_visitor(page, LOADS)

    assert [pair for pair in pairwise(seen) if pair[0] == pair[1]] == [], seen


def test_a_new_round_does_not_open_with_the_look_just_shown(visit):
    # With these rolls the round runs in order, and the next draw would take
    # its last look again if nothing held it back.
    page = visit(None, setup="Math.random = () => 0;")
    first_round = looks_of_one_visitor(page, 3)
    page.add_init_script("Math.random = () => 0.999;")

    opener = looks_over_reloads(page, 1)[0]

    assert opener != first_round[-1], first_round


def test_a_look_is_still_chosen_when_storage_is_unavailable(visit):
    page = visit(None, setup=BLOCKED_STORAGE)

    assert page.evaluate(
        "() => { try { localStorage; return false; } catch (e) { return true; } }"
    )
    assert look_of(page) in LOOKS
    expect(page.locator(".trail-tools")).to_be_visible()


def test_change_look_walks_the_looks_in_order_and_round_again(visit):
    page = visit("markup")

    seen = looks_after_presses(page, 3)

    assert seen == ["markup", "blueprint", "squares", "markup"]


@pytest.mark.parametrize(
    ("look", "announced"),
    [
        ("markup", "Look: Plan set"),
        ("blueprint", "Look: Nested squares"),
        ("squares", "Look: Marked-up print"),
    ],
)
def test_change_look_announces_the_new_look(visit, look, announced):
    page = visit(look)

    page.locator(tool("shuffle")).click()

    expect(page.get_by_role("status")).to_have_text(announced)


@pytest.mark.parametrize("reduced_motion", ["no-preference", "reduce"])
def test_pressing_change_look_fast_causes_no_script_error(visit, reduced_motion):
    page = visit("markup", reduced_motion=reduced_motion)

    page.locator(tool("shuffle")).focus()
    page.keyboard.type("\n" * 8)
    come_to_rest(page)

    assert look_of(page) in LOOKS


@pytest.mark.parametrize("look", DRAWINGS)
def test_a_look_that_leaves_takes_its_drawings_with_it(visit, look):
    page = visit(look)
    open_entries(page, "experience", LONG_ROLE, LONG_PROJECT)
    expect(page.locator(DRAWINGS[look])).not_to_have_count(0)

    change_look(page)

    expect(page.locator(DRAWINGS[look])).to_have_count(0)


@every_look
def test_changing_look_in_mid_morph_leaves_no_drawing_of_the_old_one(visit, look):
    page = visit(look)
    click_control(page, "experience")

    # Both at once, so the look changes while the role is still opening.
    page.evaluate(
        """([role, shuffle]) => {
          document.querySelector(`#${role} > details > summary`).click();
          document.querySelector(shuffle).click();
        }""",
        [LONG_ROLE, tool("shuffle")],
    )
    page.wait_for_function(
        "old => document.documentElement.dataset.theme !== old", arg=look
    )
    come_to_rest(page)

    expect(page.locator(DRAWINGS.get(look, "body > svg, body > canvas"))).to_have_count(
        0
    )
    assert is_open(page, LONG_ROLE)
