"""A person finds an offer, sees how it matches, and decides what becomes of it."""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.browser.manners import assert_nothing_runs_off_the_side, complaints
from tests.browser.views import DESKTOP, PHONE
from tests.support.control_center import COBOL, PYTHON

EDIT_SEARCH = '[data-id="edit-search"]'

# Keeps what the server tells the page until the test lets it through.
HOLD_THE_NEWS = """
  const listen = EventSource.prototype.addEventListener;
  window.held = null;
  EventSource.prototype.addEventListener = function (type, hear) {
    listen.call(this, type, (event) => (window.held ? window.held.push(() => hear(event)) : hear(event)));
  };
"""


def line(page: Page, title: str) -> Locator:
    return page.get_by_role("link", name=title)


def button(page: Page, name: str) -> Locator:
    return page.get_by_role("button", name=name)


def match(page: Page, title: str = "Agent Engineer") -> None:
    line(page, title).click()
    expect(page.get_by_role("heading", name=title)).to_be_visible()
    button(page, "Match it with my CV").click()
    expect(page.get_by_role("region", name="The match in words")).to_be_visible()


def chosen(page: Page) -> Locator:
    return page.get_by_role("region", name="The chosen offer")


def column(page: Page, title: str) -> Locator:
    return page.get_by_role("region", name=title)


@pytest.fixture
def looked(enter) -> Page:
    page = enter()
    page.goto(page.url + "#find")
    page.locator('[data-id="first-look"]').click()
    expect(page.locator("a.find")).to_have_count(3)
    return page


@pytest.fixture
def matched(looked: Page) -> Page:
    match(looked)
    return looked


class TestFinding:
    def test_the_boards_are_asked_only_when_the_person_says_so(self, enter):
        page = enter()
        page.goto(page.url + "#find")
        expect(page.get_by_text("1 board, not looked at yet")).to_be_visible()
        expect(page.locator("a.find")).to_have_count(0)

    def test_an_offer_is_shown_and_never_run(self, looked):
        line(looked, "Search Engineer").click()
        expect(looked.locator(".posting")).to_contain_text("<img src=x")
        assert looked.title() != "run"

    def test_a_few_letters_leave_the_offers_they_name(self, looked):
        looked.get_by_role("searchbox").fill("ranking")
        expect(looked.locator("a.find")).to_have_count(1)
        expect(line(looked, "Ranking Engineer")).to_be_visible()

    def test_a_filter_takes_no_more_than_the_server_does(self, looked):
        box = looked.get_by_role("searchbox")
        box.press_sequentially("x" * 81)
        expect(box).to_have_value("x" * 80)
        expect(looked.get_by_text("No offer of this age names")).to_be_visible()

    def test_a_company_without_a_board_is_refused_with_the_reason(
        self, looked, script_errors
    ):
        looked.locator(EDIT_SEARCH).click()
        looked.get_by_label("Link to a job").fill("https://jobs.lever.co/bolt/1")
        button(looked, "Add this company").click()
        expect(looked.get_by_role("status").last).to_contain_text("Bolt: it has no")
        # The browser logs the refusal by itself.
        script_errors.clear()

    def test_titles_are_changed_in_words(self, looked):
        looked.locator(EDIT_SEARCH).click()
        looked.get_by_label("Titles to leave out").fill("ranking, search")
        looked.get_by_role("button", name="Save", exact=True).click()
        expect(looked.locator("a.find")).to_have_count(1)


class TestNarrowing:
    def test_only_the_offers_of_the_last_month_until_told_otherwise(self, looked):
        expect(line(looked, "Archive Engineer")).to_have_count(0)
        button(looked, "Any time 4").click()
        expect(line(looked, "Archive Engineer")).to_be_visible()

    def test_the_age_asked_for_is_remembered(self, looked):
        button(looked, "Week 1").click()
        expect(looked.locator("a.find")).to_have_count(1)
        looked.reload()
        expect(button(looked, "Week 1")).to_have_attribute("aria-pressed", "true")
        expect(looked.locator("a.find")).to_have_count(1)

    def test_nothing_so_recent_offers_the_next_that_has_some(self, looked):
        button(looked, "Week 1").click()
        looked.get_by_role("searchbox").fill("search")
        expect(looked.get_by_text("No offer of this age names")).to_be_visible()
        button(looked, "Show the last month: 1").click()
        expect(line(looked, "Search Engineer")).to_be_visible()

    def test_the_offers_of_one_company(self, looked):
        looked.locator(EDIT_SEARCH).click()
        looked.get_by_label("Link to a job").fill("https://jobs.ashbyhq.com/cog/1")
        button(looked, "Add this company").click()
        expect(looked.locator("a.find")).to_have_count(4)
        looked.keyboard.press("Escape")
        looked.get_by_label("Where from").select_option("Cog (1)")
        expect(looked.locator("a.find")).to_have_count(1)
        expect(chosen(looked)).to_contain_text("From Cog’s own job board")
        button(looked, "Not for me").click()
        expect(looked.get_by_text("every offer of this company")).to_be_visible()
        button(looked, "From everywhere").click()
        expect(looked.get_by_text("To go through: 3")).to_be_visible()

    def test_each_offer_says_where_it_comes_from(self, looked):
        expect(line(looked, "Agent Engineer")).to_contain_text("Company board")
        line(looked, "Agent Engineer").click()
        expect(chosen(looked)).to_contain_text("From Acme’s own job board, on Ashby")


class TestChoosing:
    def test_beside_the_list_there_is_always_an_offer(self, looked):
        first = looked.locator("a.find").first
        expect(first).to_have_attribute("aria-current", "true")
        title = first.locator(".name").inner_text()
        expect(chosen(looked).get_by_role("heading", name=title)).to_be_visible()

    def test_the_person_goes_along_to_the_match(self, matched):
        steps = matched.get_by_role("navigation", name="Steps of this offer")
        expect(steps.locator("[aria-current=step]")).to_contain_text("Match")
        expect(matched.get_by_role("heading", level=1)).to_contain_text("Agent")

    def test_the_keyboard_goes_along_too(self, matched):
        assert matched.evaluate("document.activeElement !== document.body")
        button(matched, "Tailor my CV to it").press("Enter")
        button(matched, "Approve and send").press("Enter")
        expect(matched.locator("#sheet")).to_be_focused()

    def test_a_saved_one_put_away_says_where_it_went(self, looked):
        button(looked, "Save for later").click()
        looked.get_by_role("link", name="Your offers, 1 saved").click()
        button(looked, "Not for me").click()
        expect(looked.get_by_role("status").last).to_contain_text("under “Not for you”")
        assert looked.evaluate("document.activeElement !== document.body")

    def test_one_who_went_through_all_is_told_so(self, looked):
        button(looked, "Any time").click()
        rows = looked.locator("a.find")
        expect(rows).to_have_count(4)
        for title in rows.locator(".name").all_inner_texts():
            expect(chosen(looked).get_by_role("heading", name=title)).to_be_visible()
            button(looked, "Not for me").click()
        expect(looked.get_by_text("You went through every offer")).to_be_visible()
        expect(chosen(looked).get_by_role("heading")).to_have_count(0)

    def test_a_second_click_before_the_next_offer_comes_decides_nothing(self, looked):
        first, second, third = (
            looked.locator("a.find .name").nth(place).inner_text() for place in range(3)
        )
        line(looked, first).click()
        expect(chosen(looked).get_by_role("heading", name=first)).to_be_visible()
        button(looked, "Not for me").click()
        expect(looked.get_by_text("Not for you: 1")).to_be_visible()
        expect(chosen(looked).get_by_role("heading", name=second)).to_be_visible()
        address = line(looked, third).get_attribute("href").removeprefix("#find/")
        held = []
        looked.route(f"**/api/finds/{address}", held.append)
        button(looked, "Not for me").click()
        expect(looked.get_by_text("Not for you: 2")).to_be_visible()

        button(looked, "Not for me").click()

        expect(line(looked, third)).to_have_attribute("aria-current", "true")
        for answer in held:
            answer.continue_()
        expect(chosen(looked).get_by_role("heading", name=third)).to_be_visible()
        expect(looked.get_by_text("Not for you: 2")).to_be_visible()

    def test_the_list_goes_on_with_the_next_one(self, matched):
        matched.go_back()
        expect(matched.locator("a.find")).to_have_count(2)
        expect(button(matched, "Match it with my CV")).to_be_visible()

    def test_a_look_at_something_else_leads_back_to_the_same_offer(self, looked):
        line(looked, "Search Engineer").click()
        expect(looked.get_by_role("heading", name="Search Engineer")).to_be_visible()
        looked.get_by_role("link", name="Your offers").click()
        button(looked, "Go through them").click()
        expect(line(looked, "Search Engineer")).to_have_attribute(
            "aria-current", "true"
        )

    def test_what_was_matched_stands_among_the_persons_offers(self, matched):
        matched.get_by_role("link", name="Your offers").click()
        card = column(matched, "Decide which to go for").get_by_role("listitem")
        expect(card).to_contain_text("Agent Engineer")
        expect(card).to_contain_text("1 partly · 1 gap")
        expect(card).to_contain_text("Match 33 of 100")

    def test_what_was_saved_waits_to_be_matched(self, looked):
        save = button(looked, "Save for later")
        save.click()
        expect(looked.locator("a.find")).to_have_count(2)
        save.click()
        expect(looked.locator("a.find")).to_have_count(1)
        looked.goto(looked.url.split("#")[0] + "#offers")
        button(looked, "Match them all").click()
        cards = column(looked, "Decide which to go for").get_by_role("listitem")
        expect(cards).to_have_count(2)

    def test_the_first_few_are_matched_at_once(self, looked):
        button(looked, "Match the first 3").click()
        cards = column(looked, "Decide which to go for").get_by_role("listitem")
        expect(cards).to_have_count(3)
        expect(cards.first).to_contain_text("Match 33 of 100")

    def test_one_that_is_not_worth_it_can_be_put_away_after_its_match(self, matched):
        button(matched, "Not for me").click()
        expect(column(matched, "Decide which to go for")).to_be_visible()
        expect(matched.get_by_text("Put away: 1")).to_be_visible()


class TestDecidingByKeys:
    def test_dismissing_goes_on_to_the_next_and_can_be_undone(self, looked):
        first, second = (looked.locator("a.find").nth(place) for place in (0, 1))
        [gone, following] = [
            row.locator(".name").inner_text() for row in (first, second)
        ]
        first.click()
        expect(looked.get_by_role("heading", name=gone)).to_be_visible()
        first.press("x")
        expect(looked.get_by_role("heading", name=following)).to_be_visible()
        expect(line(looked, following)).to_be_focused()
        line(looked, following).press("u")
        expect(looked.get_by_role("heading", name=gone)).to_be_visible()
        expect(line(looked, gone)).to_be_focused()

    def test_deciding_faster_than_the_list_never_goes_back_to_one_put_away(
        self, looked
    ):
        looked.add_init_script(HOLD_THE_NEWS)
        looked.reload()
        rows = looked.locator("a.find")
        expect(rows).to_have_count(3)
        undecided, second, third = rows.locator(".name").all_inner_texts()
        line(looked, second).click()
        expect(chosen(looked).get_by_role("heading", name=second)).to_be_visible()
        looked.evaluate("window.held = []")
        line(looked, second).press("x")
        expect(chosen(looked).get_by_role("heading", name=third)).to_be_visible()

        line(looked, third).press("x")

        expect(chosen(looked).get_by_role("heading", name=undecided)).to_be_visible()
        looked.evaluate("window.held.forEach((hear) => hear()); window.held = null")
        expect(looked.get_by_text("Not for you: 2")).to_be_visible()
        expect(chosen(looked).get_by_role("heading", name=undecided)).to_be_visible()

    def test_arrows_move_along_the_list(self, looked):
        rows = looked.locator("a.find")
        rows.nth(0).focus()
        rows.nth(0).press("ArrowDown")
        expect(rows.nth(1)).to_be_focused()
        expect(rows.nth(1)).to_have_attribute("aria-current", "true")

    def test_letters_typed_elsewhere_decide_nothing(self, looked):
        looked.locator("a.find").nth(0).click()
        looked.get_by_role("searchbox").press_sequentially("xsm")
        expect(looked.get_by_text("No offer of this age names")).to_be_visible()
        looked.get_by_role("searchbox").fill("")
        expect(looked.locator("a.find")).to_have_count(3)


class TestTheMatch:
    def test_each_answer_has_a_wire_and_a_gap_has_none(self, matched):
        expect(matched.locator("path.wire")).to_have_count(1)
        expect(button(matched, PYTHON.area)).to_contain_text("Partly")
        expect(button(matched, COBOL.area)).to_contain_text("Gap")

    def test_a_point_shows_their_words_beside_the_cv(self, matched):
        words = matched.get_by_role("region", name="The match in words")
        expect(words).to_contain_text("Cobol")
        button(matched, PYTHON.area).click()
        expect(words.locator("q")).to_have_text(PYTHON.quote)
        expect(words).to_contain_text(PYTHON.missing)
        expect(matched.locator("path.wire.on")).to_have_count(1)

    def test_one_figure_sums_it_up(self, matched):
        """Python in part, which is required, and no Cobol, which is a plus."""
        expect(matched.locator("#top .dial")).to_have_text("Match 33 of 100")

    def test_their_words_are_marked_in_the_offer_by_how_they_are_met(self, matched):
        expect(matched.locator("mark.partly")).to_have_text(PYTHON.quote)
        button(matched, COBOL.area).click()
        expect(matched.locator("mark.no")).to_have_class("no on")

    def test_choosing_never_moves_the_drawing(self, matched):
        drawing = matched.locator(".wiring")
        before = drawing.bounding_box()
        button(matched, COBOL.area).click()
        expect(button(matched, "Back to the whole")).to_be_visible()
        assert drawing.bounding_box() == before

    def test_going_back_to_the_whole_keeps_the_place(self, matched):
        button(matched, COBOL.area).click()
        button(matched, "Back to the whole").click()
        expect(button(matched, COBOL.area)).to_be_focused()

    def test_the_work_tells_which_points_it_answers(self, matched):
        matched.locator("button.work").click()
        words = matched.get_by_role("region", name="The match in words")
        expect(words.locator("strong")).to_have_text(PYTHON.area)
        expect(button(matched, PYTHON.area)).to_have_class("ask on")


class TestTailoring:
    def test_what_was_read_goes_along_to_the_desk(self, matched):
        button(matched, "Tailor my CV to it").click()
        expect(
            matched.get_by_role("heading", name="What decides this job?")
        ).to_be_visible()
        matched.get_by_role("link", name="Match").click()
        expect(matched.locator("#sheet path.wire")).to_have_count(1)

    def test_a_gap_is_settled_where_it_is_seen(self, matched):
        button(matched, "Tailor my CV to it").click()
        matched.get_by_role("link", name="Match").click()
        desk = matched.locator("#sheet")
        expect(desk.get_by_role("heading", name="1 point needs you")).to_be_visible()
        desk.get_by_role("button", name="Leave it open").click()
        expect(
            desk.get_by_role("heading", name="Nothing here needs you")
        ).to_be_visible()

    def test_going_back_leads_to_the_desk_it_has_now(self, matched):
        button(matched, "Tailor my CV to it").click()
        expect(matched.get_by_label("Message to Claude")).to_be_visible()
        matched.go_back()
        expect(matched.locator("#sheet path.wire")).to_have_count(1)
        expect(matched.get_by_label("Message to Claude")).to_be_visible()


class TestOnAPhone:
    @pytest.fixture
    def phone(self, enter) -> Page:
        page = enter(PHONE)
        page.goto(page.url + "#find")
        button(page, "Look now").first.click()
        expect(page.locator("a.find")).to_have_count(3)
        return page

    def test_the_match_comes_before_the_words_of_the_offer(self, phone):
        match(phone)
        drawing = phone.locator(".plan").bounding_box()
        assert drawing["y"] < phone.locator(".posting").bounding_box()["y"]

    def test_the_way_back_leads_to_the_same_place(self, phone):
        last = line(phone, "Search Engineer")
        last.scroll_into_view_if_needed()
        before = phone.evaluate("scrollY")
        assert before > 0
        last.click()
        phone.get_by_role("link", name="All of them").click()
        expect(last).to_be_in_viewport()

    def test_a_step_of_the_desk_comes_into_view(self, phone):
        match(phone)
        button(phone, "Tailor my CV to it").click()
        phone.get_by_role("link", name="Send").click()
        expect(phone.get_by_role("heading", name="Send it")).to_be_in_viewport()


@pytest.mark.parametrize("window", [DESKTOP, PHONE], ids=lambda w: w.name)
class TestForEveryone:
    @pytest.fixture
    def page(self, enter, window) -> Page:
        page = enter(window)
        page.goto(page.url + "#find")
        return page

    def test_before_the_first_look(self, page):
        expect(button(page, "Look now").first).to_be_visible()
        assert complaints(page) == ""
        assert_nothing_runs_off_the_side(page)

    def test_the_list_and_a_match(self, page):
        button(page, "Look now").first.click()
        expect(page.locator("a.find")).to_have_count(3)
        assert complaints(page) == ""
        match(page)
        button(page, PYTHON.area).click()
        assert complaints(page) == ""
        assert_nothing_runs_off_the_side(page)

    def test_what_to_look_for(self, page):
        page.locator(EDIT_SEARCH).click()
        expect(page.get_by_label("Places")).to_be_visible()
        assert complaints(page) == ""
        assert_nothing_runs_off_the_side(page)
