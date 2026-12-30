"""A person finds an offer, sees how it matches, and decides what becomes of it."""

from __future__ import annotations

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.browser.manners import assert_nothing_runs_off_the_side, complaints
from tests.browser.views import DESKTOP, PHONE
from tests.support.control_center import COBOL, PYTHON

EDIT_SEARCH = '[data-id="edit-search"]'


def line(page: Page, title: str) -> Locator:
    return page.get_by_role("link", name=title)


def button(page: Page, name: str) -> Locator:
    return page.get_by_role("button", name=name)


def read(page: Page, title: str = "Agent Engineer") -> None:
    line(page, title).click()
    button(page, "Read it with Claude").click()
    expect(page.get_by_role("region", name="The match in words")).to_be_visible()


@pytest.fixture
def looked(enter) -> Page:
    page = enter()
    page.goto(page.url + "#find")
    page.locator('[data-id="first-look"]').click()
    expect(page.locator("a.find")).to_have_count(3)
    return page


@pytest.fixture
def matched(looked: Page) -> Page:
    read(looked)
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
        looked.get_by_role("searchbox").fill("rank")
        expect(looked.locator("a.find")).to_have_count(1)
        expect(line(looked, "Ranking Engineer")).to_be_visible()

    def test_a_filter_takes_no_more_than_the_server_does(self, looked):
        box = looked.get_by_role("searchbox")
        box.press_sequentially("x" * 81)
        expect(box).to_have_value("x" * 80)
        expect(looked.get_by_text("No offer names")).to_be_visible()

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

    def test_arrows_move_along_the_list(self, looked):
        rows = looked.locator("a.find")
        rows.nth(0).focus()
        rows.nth(0).press("ArrowDown")
        expect(rows.nth(1)).to_be_focused()
        expect(rows.nth(1)).to_have_attribute("aria-current", "true")

    def test_letters_typed_elsewhere_decide_nothing(self, looked):
        looked.locator("a.find").nth(0).click()
        looked.get_by_role("searchbox").press_sequentially("xlx")
        expect(looked.get_by_text("Put away")).to_have_count(0)


class TestTheMatch:
    def test_each_answer_has_a_wire_and_a_gap_has_none(self, matched):
        expect(matched.locator("path.wire")).to_have_count(1)
        expect(button(matched, PYTHON.area)).to_contain_text("Partly")
        expect(button(matched, COBOL.area)).to_contain_text("Gap")
        expect(line(matched, "Agent Engineer")).to_contain_text("1 partly · 1 gap")

    def test_a_point_shows_their_words_beside_the_cv(self, matched):
        words = matched.get_by_role("region", name="The match in words")
        expect(words).to_contain_text("Cobol")
        button(matched, PYTHON.area).click()
        expect(words.locator("q")).to_have_text(PYTHON.quote)
        expect(words).to_contain_text(PYTHON.missing)
        expect(matched.locator("path.wire.on")).to_have_count(1)

    def test_one_figure_sums_it_up_in_the_list_and_on_the_offer(self, matched):
        """Python in part, which is required, and no Cobol, which is a plus."""
        expect(line(matched, "Agent Engineer")).to_contain_text("Match 33 of 100")
        detail = matched.get_by_role("region", name="The chosen offer")
        expect(detail.locator(".dial")).to_have_text("Match 33 of 100")
        expect(line(matched, "Search Engineer")).not_to_contain_text("of 100")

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
        expect(matched.get_by_role("tabpanel").locator("path.wire")).to_have_count(1)

    def test_a_gap_is_settled_where_it_is_seen(self, matched):
        button(matched, "Tailor my CV to it").click()
        desk = matched.get_by_role("tabpanel")
        expect(desk.get_by_role("heading", name="1 point needs you")).to_be_visible()
        desk.get_by_role("button", name="Leave it open").click()
        expect(
            desk.get_by_role("heading", name="Nothing here needs you")
        ).to_be_visible()

    def test_an_offer_taken_leads_back_to_its_desk(self, matched):
        button(matched, "Tailor my CV to it").click()
        expect(matched.get_by_role("tabpanel")).to_be_visible()
        matched.go_back()
        button(matched, "Go on with your CV").click()
        expect(matched.get_by_role("tabpanel")).to_be_visible()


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
        read(page)
        button(page, PYTHON.area).click()
        assert complaints(page) == ""
        assert_nothing_runs_off_the_side(page)

    def test_what_to_look_for(self, page):
        page.locator(EDIT_SEARCH).click()
        expect(page.get_by_label("Places")).to_be_visible()
        assert complaints(page) == ""
        assert_nothing_runs_off_the_side(page)
