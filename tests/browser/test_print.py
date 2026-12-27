"""Paper gets the content in ink, whatever look the reader had on screen."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page

from tests.browser.reader import open_entries
from tests.browser.views import every_look
from tests.support.html_page_data import LONG_PROJECT, LONG_ROLE

LEVELS = ("experience", LONG_ROLE, LONG_PROJECT)
_SHOWN_DRAWINGS = """() => [...document.querySelectorAll('svg, canvas')]
  .filter((el) => el.getClientRects().length)
  .map((el) => el.outerHTML.slice(0, 80))"""
# What a look sets, on the parts of the page every look restyles.
_DRESS = """() => ['body', '.entry[data-level="1"]', '.entry-title', '.intro-name',
    '.entry > details > summary'].map((selector) => {
  const style = getComputedStyle(document.querySelector(selector));
  return [selector, style.color, style.backgroundColor, style.fontFamily,
    style.borderTopWidth, style.textTransform].join(' | ');
})"""


def undressed(page: Page) -> list[str]:
    """The same parts with no look named, which leaves the base styles alone."""
    look = page.evaluate("() => document.documentElement.dataset.theme")
    page.evaluate("() => document.documentElement.removeAttribute('data-theme')")
    plain = page.evaluate(_DRESS)
    page.evaluate("look => { document.documentElement.dataset.theme = look; }", look)
    return plain


def pages_in(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf))


@pytest.mark.parametrize("look", ["markup", "blueprint"])
def test_no_drawing_of_a_look_reaches_paper(visit, look):
    page = visit(look)
    open_entries(page, *LEVELS)
    assert page.evaluate(_SHOWN_DRAWINGS), "the look drew nothing on screen"

    page.emulate_media(media="print")

    assert page.evaluate(_SHOWN_DRAWINGS) == []


@every_look
def test_the_look_does_not_apply_to_paper(visit, look):
    page = visit(look, reduced_motion="reduce")
    assert page.evaluate(_DRESS) != undressed(page), "the look is not on screen"

    page.emulate_media(media="print")

    assert page.evaluate(_DRESS) == undressed(page)


def pages_printed(page: Page) -> int:
    open_entries(page, *LEVELS)
    return pages_in(page.pdf(format="A4"))


@every_look
def test_a_print_takes_as_many_pages_with_the_assets_as_without(visit, look):
    published = pages_printed(visit(look))

    alone = pages_printed(visit(look, assets=False))

    assert published == alone > 1
