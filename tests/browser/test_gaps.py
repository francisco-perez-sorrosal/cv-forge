"""A person sees which gaps keep coming back, and says what to do about each."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

from tests.browser.control_room import AND_MORE
from tests.browser.manners import assert_nothing_runs_off_the_side, complaints
from tests.browser.views import DESKTOP, PHONE
from tests.support.control_center import COBOL, PYTHON

COBOL_GAP = COBOL.area + AND_MORE
PYTHON_GAP = PYTHON.area + AND_MORE
TOLD = "I kept a Cobol ledger at Beta in 2012."


def button(page: Page, name: str):
    return page.get_by_role("button", name=name, exact=True)


def gap(page: Page, name: str):
    return page.get_by_role("region", name="Gaps").get_by_role("link", name=name)


def chosen(page: Page):
    return page.get_by_role("region", name="The chosen gap")


def band(page: Page):
    return page.get_by_role("navigation", name="Gaps that keep coming back")


def match_all(page: Page) -> None:
    """Have the three offers of the last month read, which brings six gaps."""
    page.goto(page.url.split("#")[0] + "#find")
    button(page, "Look now").first.click()
    expect(page.locator("a.find")).to_have_count(3)
    button(page, "Match the first 3").click()
    expect(band(page)).to_contain_text(AND_MORE)


@pytest.fixture
def matched(enter) -> Page:
    page = enter()
    match_all(page)
    return page


@pytest.fixture
def gaps(matched) -> Page:
    band(matched).get_by_role("link", name=COBOL_GAP).click()
    expect(chosen(matched).get_by_role("heading", name=COBOL_GAP)).to_be_visible()
    return matched


class TestOverTheOffers:
    def test_nothing_is_said_before_an_offer_is_matched(self, enter):
        page = enter()
        expect(page.get_by_role("heading", name="Choose offers")).to_be_visible()
        expect(page.locator(".coming-back")).to_have_count(0)

    def test_what_keeps_coming_back_is_named_with_how_often(self, matched):
        expect(band(matched).get_by_role("listitem")).to_have_count(2)
        expect(band(matched)).to_contain_text(f"{PYTHON_GAP} in 3 of 3 offers")

    def test_before_any_match_the_sheet_leads_to_the_finder(self, enter):
        page = enter()
        page.goto(page.url + "#gaps")
        page.get_by_role("link", name="Find offers").click()
        expect(page.get_by_role("heading", name="Find offers")).to_be_visible()


class TestOneGap:
    def test_who_asks_and_what_closing_it_would_bring(self, gaps):
        asking = chosen(gaps).locator(".askers > li")
        expect(asking).to_have_count(3)
        expect(asking.first.locator("q")).to_have_text(COBOL.quote)
        expect(asking.first.locator(".gain")).to_contain_text("33")
        expect(asking.first.locator(".gain b")).to_have_text("67")

    def test_what_the_cv_data_says_near_it(self, gaps):
        gap(gaps, PYTHON_GAP).click()
        expect(chosen(gaps).locator(".near li")).not_to_have_count(0)

    def test_an_offer_leads_to_its_match_and_the_match_back(self, gaps):
        chosen(gaps).get_by_role("link", name="Ranking Engineer").click()
        gaps.get_by_role("button", name=COBOL.area).click()
        words = gaps.get_by_role("region", name="The match in words")
        expect(words).to_contain_text("2 other offers you matched ask for this too")
        words.get_by_role("link", name="Say what you will do").click()
        expect(chosen(gaps).get_by_role("heading", name=COBOL_GAP)).to_be_visible()

    def test_one_that_nobody_asks_for_says_so(self, gaps):
        gaps.goto(gaps.url.split("#")[0] + "#gaps/none%2Fof%20them")
        expect(chosen(gaps)).to_contain_text("No offer you matched asks for this")


class TestTheAnswer:
    def test_to_learn_is_kept_and_taken_back(self, gaps):
        button(gaps, "I want to learn it").click()
        expect(gaps.get_by_role("heading", name="To learn: 1")).to_be_visible()
        expect(button(gaps, "I want to learn it")).to_have_attribute(
            "aria-pressed", "true"
        )
        gaps.reload()
        button(gaps, "I want to learn it").click()
        expect(gaps.get_by_role("heading", name="To learn: 1")).to_have_count(0)

    def test_one_not_for_them_leaves_the_band(self, gaps):
        button(gaps, "Not for me").click()
        expect(gaps.get_by_text("Not for you: 1")).to_be_visible()
        gaps.get_by_role("link", name="Your offers").click()
        expect(band(gaps).get_by_role("listitem")).to_have_count(1)

    def test_what_was_done_becomes_a_request_for_the_cv_data(self, gaps):
        button(gaps, "I have done this").click()
        gaps.get_by_label("What you did, where and when").fill(TOLD)
        button(gaps, "Keep it").click()
        expect(chosen(gaps).locator("blockquote")).to_have_text(TOLD)
        button(gaps, "Copy the request…").click()
        request = gaps.get_by_label("The request", exact=True)
        assert f"“{COBOL_GAP}”\n{TOLD}" in request.input_value()
        assert COBOL.quote not in request.input_value()

    def test_the_request_is_copied(self, gaps):
        gaps.context.grant_permissions(["clipboard-read", "clipboard-write"])
        button(gaps, "I have done this").click()
        gaps.get_by_label("What you did, where and when").fill(TOLD)
        button(gaps, "Keep it").click()
        button(gaps, "Add 1 to my CV data…").click()
        button(gaps, "Copy it").click()
        expect(gaps.get_by_text("Copied. Paste it into Claude Code.")).to_be_visible()
        assert TOLD in gaps.evaluate("navigator.clipboard.readText()")

    def test_words_not_kept_yet_are_there_on_the_way_back(self, gaps):
        button(gaps, "I have done this").click()
        gaps.get_by_label("What you did, where and when").fill(TOLD)
        gap(gaps, PYTHON_GAP).click()
        expect(chosen(gaps).get_by_role("heading", name=PYTHON_GAP)).to_be_visible()
        gap(gaps, COBOL_GAP).click()
        button(gaps, "I have done this").click()
        expect(gaps.get_by_label("What you did, where and when")).to_have_value(TOLD)

    def test_words_taken_back_are_not_lost(self, gaps):
        button(gaps, "I have done this").click()
        gaps.get_by_label("What you did, where and when").fill(TOLD)
        button(gaps, "Keep it").click()
        button(gaps, "Not for me").click()
        expect(gaps.get_by_text("Not for you: 1")).to_be_visible()
        button(gaps, "I have done this").click()
        expect(gaps.get_by_label("What you did, where and when")).to_have_value(TOLD)

    def test_reading_again_closes_what_the_cv_data_shows_now(self, gaps):
        chosen(gaps).get_by_role("link", name="Ranking Engineer").click()
        button(gaps, "Tailor my CV to it").click()
        expect(gaps.get_by_label("Message to Claude")).to_be_visible()
        gaps.goto(gaps.url.split("#")[0] + "#gaps")
        gap(gaps, COBOL_GAP).click()
        button(gaps, "I have done this").click()
        gaps.get_by_label("What you did, where and when").fill(TOLD)
        button(gaps, "Keep it").click()
        button(gaps, "Read the 3 offers again").click()
        # The offer with a CV is read at its desk, where it answers this now.
        expect(chosen(gaps).locator(".askers > li")).to_have_count(2)

    def test_an_edit_of_kept_words_is_not_lost(self, gaps):
        button(gaps, "I have done this").click()
        words = gaps.get_by_label("What you did, where and when")
        words.fill("Old words.")
        button(gaps, "Keep it").click()
        expect(chosen(gaps).locator("blockquote")).to_have_text("Old words.")
        button(gaps, "I have done this").click()
        words.fill(TOLD)
        button(gaps, "Not for me").click()
        expect(gaps.get_by_text("Not for you: 1")).to_be_visible()
        button(gaps, "I have done this").click()
        expect(words).to_have_value(TOLD)


class TestWhileOthersAreRead:
    """News comes in from a second window, as it does from a reading."""

    @pytest.fixture
    def one_matched(self, enter) -> Page:
        page = enter()
        page.goto(page.url + "#find")
        button(page, "Look now").first.click()
        expect(page.locator("a.find")).to_have_count(3)
        match_first(page)
        return page

    def test_the_words_being_written_go_along_to_the_new_name(self, one_matched):
        page = one_matched
        page.goto(page.url.split("#")[0] + "#gaps")
        gap(page, COBOL.area).click()
        button(page, "I have done this").click()
        words = page.get_by_label("What you did, where and when")
        words.fill("I kept a ledger.")
        for _ in range(len(" ledger.")):
            page.keyboard.press("ArrowLeft")
        elsewhere(page)
        expect(chosen(page).get_by_role("heading", name=COBOL_GAP)).to_be_visible()
        expect(words).to_be_focused()
        page.keyboard.type(" Cobol")
        expect(words).to_have_value("I kept a Cobol ledger.")
        button(page, "Keep it").click()
        expect(chosen(page).locator("blockquote")).to_have_text(
            "I kept a Cobol ledger."
        )

    def test_the_point_looked_at_stays_marked_in_the_offer(self, one_matched):
        page = one_matched
        page.get_by_role("button", name=COBOL.area).click()
        expect(page.locator("mark.on")).to_have_text(COBOL.quote)
        elsewhere(page)
        words = page.get_by_role("region", name="The match in words")
        expect(words).to_contain_text("1 other offer you matched asks for this too")
        expect(page.locator("mark.on")).to_have_text(COBOL.quote)


def match_first(page: Page) -> None:
    """Match the first offer of the list, and wait until it is read."""
    button(page, "Match it with my CV").click()
    expect(page.get_by_role("button", name=COBOL.area)).to_be_visible()


def elsewhere(page: Page) -> None:
    """Match one more offer in another window."""
    other = page.context.new_page()
    other.goto(page.url.split("#")[0] + "#find")
    expect(other.locator("a.find")).to_have_count(2)
    match_first(other)
    other.close()


class TestOnAPhone:
    def test_the_list_and_a_gap_take_turns(self, enter):
        page = enter(PHONE)
        match_all(page)
        page.get_by_role("link", name="All gaps").click()
        expect(gap(page, COBOL_GAP)).to_be_visible()
        expect(chosen(page)).to_be_hidden()
        gap(page, COBOL_GAP).click()
        expect(chosen(page).get_by_role("heading", name=COBOL_GAP)).to_be_in_viewport()
        page.get_by_role("link", name="All gaps").click()
        expect(gap(page, COBOL_GAP)).to_be_in_viewport()


@pytest.mark.parametrize("window", [DESKTOP, PHONE], ids=lambda w: w.name)
class TestForEveryone:
    def test_every_state_of_the_sheet(self, enter, window):
        page = enter(window)
        match_all(page)
        assert complaints(page) == ""
        assert_nothing_runs_off_the_side(page)
        band(page).get_by_role("link", name=COBOL_GAP).click()
        button(page, "I have done this").click()
        assert complaints(page) == ""
        page.get_by_label("What you did, where and when").fill(TOLD)
        button(page, "Keep it").click()
        expect(chosen(page).locator("blockquote")).to_be_visible()
        assert complaints(page) == ""
        assert_nothing_runs_off_the_side(page)
        button(page, "Copy the request…").click()
        assert complaints(page) == ""
