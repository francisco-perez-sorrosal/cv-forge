"""A person takes one offer from the posting to a CV somebody can open."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Page, expect

from tests.browser.control_room import (
    NEW_WORDS,
    QUESTION,
    Room,
    control_room,
)
from tests.browser.test_accessibility import RULE_SETS
from tests.browser.views import DESKTOP, PHONE, Window
from tests.support.control_center import COBOL, OFFER, PYTHON

TABS = ("Pages", "Content", "Offer", "Finish")


@pytest.fixture
def room(tmp_path) -> Iterator[Room]:
    with control_room(tmp_path / "control") as running:
        yield running


@pytest.fixture
def enter(room: Room, watched_context) -> Callable[..., Page]:
    """Open the printed address, as the program does when it starts.

    The room is asked for first, so that it closes after the pages in it.
    """

    def open_page(window: Window = DESKTOP) -> Page:
        context = watched_context(
            viewport=window.viewport, reduced_motion="reduce", accept_downloads=True
        )
        page = context.new_page()
        page.goto(room.door)
        return page

    return open_page


def press(page: Page, name: str) -> None:
    page.get_by_role("button", name=name, exact=True).click()


def turn_to(page: Page, tab: str) -> None:
    page.get_by_role("tab", name=tab, exact=True).click()


def say(page: Page, words: str) -> None:
    page.get_by_label("Message to Claude").fill(words)
    page.keyboard.press("Enter")


def add_offer(page: Page, text: str = OFFER) -> None:
    page.get_by_label("The offer").fill(text)
    press(page, "Read it with Claude")
    expect(page.get_by_text(QUESTION)).to_be_visible()


def draft(page: Page) -> None:
    add_offer(page)
    page.get_by_role("button", name=PYTHON.quote).click()
    press(page, "Draft my CV")
    expect(page.get_by_text("It now leads with")).to_be_visible()


@pytest.fixture
def drafted(enter) -> Page:
    page = enter()
    draft(page)
    return page


@pytest.fixture
def approved(drafted: Page) -> Page:
    turn_to(drafted, "Finish")
    press(drafted, f"It is true: {NEW_WORDS}")
    press(drafted, "Approve this version")
    expect(drafted.get_by_text("You approved this version")).to_be_visible()
    return drafted


def sheet(page: Page):
    return page.get_by_role("tabpanel")


class TestTheJourney:
    def test_the_key_leaves_the_address(self, enter, room):
        page = enter()
        expect(page.get_by_role("heading", name="A CV for each offer")).to_be_visible()
        assert page.url == f"{room.origin}/"

    def test_reading_shows_what_the_offer_asks_in_its_words(self, enter):
        page = enter()
        add_offer(page)
        expect(page.get_by_role("heading", name="Engineer, Acme")).to_be_visible()
        expect(page.get_by_role("button", name=COBOL.quote)).to_contain_text("Gap")
        expect(page.locator('[data-id="draft"]')).to_be_disabled()

    def test_a_draft_prints_and_can_be_undone_and_done_again(self, drafted):
        expect(sheet(drafted).get_by_role("img")).to_have_count(1)
        turn_to(drafted, "Content")
        expect(sheet(drafted)).to_contain_text(NEW_WORDS)
        drafted.locator('[data-id="undo-2"]').click()
        expect(sheet(drafted)).not_to_contain_text(NEW_WORDS)
        expect(drafted.get_by_text("Version 2, undone")).to_be_visible()
        turn_to(drafted, "Pages")
        press(drafted, "Redo")
        turn_to(drafted, "Content")
        expect(sheet(drafted)).to_contain_text(NEW_WORDS)

    def test_nothing_is_approved_before_the_new_words_are(self, drafted):
        turn_to(drafted, "Finish")
        expect(
            drafted.get_by_role("button", name="Approve this version")
        ).to_be_disabled()
        press(drafted, f"It is true: {NEW_WORDS}")
        expect(
            drafted.get_by_role("button", name="Approve this version")
        ).to_be_enabled()

    def test_the_pdf_arrives_under_the_name_of_the_person(self, approved):
        with approved.expect_download() as download:
            approved.get_by_role("link", name="Save the PDF").click()
        assert download.value.suggested_filename == "Ana_Test_CV.pdf"
        assert download.value.path().read_bytes().startswith(b"%PDF")

    def test_a_private_link_is_made_and_withdrawn_only_on_purpose(self, approved):
        press(approved, "Make a private link…")
        press(approved, "Not now")
        expect(approved.locator(".link")).to_have_count(0)
        press(approved, "Make a private link…")
        press(approved, "Publish it")
        expect(approved.locator(".link")).to_contain_text(".wasmer.app/")
        press(approved, "Withdraw…")
        press(approved, "Withdraw it")
        expect(approved.locator(".link")).to_have_count(0)

    def test_a_public_page_shows_its_address_before_it_is_made(self, approved):
        press(approved, "Make a public page…")
        approved.get_by_label("Name in the address").fill("Ana for Hire!")
        dialog = approved.get_by_role("dialog")
        expect(dialog).to_contain_text("https://cv-ana-for-hire.wasmer.app/")
        press(approved, "Publish it")
        expect(approved.locator(".link")).to_contain_text("cv-ana-for-hire")

    def test_an_application_is_kept_on_its_sheet(self, approved):
        press(approved, "I applied")
        approved.goto(approved.url.split("#")[0] + "#applications")
        expect(
            approved.get_by_role("cell", name="Engineer, Acme Madrid")
        ).to_be_visible()
        expect(approved.get_by_text("Applied on")).to_be_visible()


class TestTalking:
    def test_the_agent_can_be_stopped_while_it_writes(self, drafted):
        say(drafted, "Talk for ever")
        expect(drafted.get_by_text("Once upon a time")).to_be_visible()
        press(drafted, "Stop")
        expect(drafted.get_by_text("You stopped Claude here")).to_be_visible()
        expect(drafted.get_by_role("button", name="Send", exact=True)).to_be_visible()

    def test_a_statement_can_be_taken_into_the_message(self, drafted):
        turn_to(drafted, "Content")
        sheet(drafted).get_by_role("button", name="Ask about it").first.click()
        expect(drafted.get_by_label("Message to Claude")).to_be_focused()
        say(drafted, "Is this one strong?")
        mine = drafted.get_by_role("log").locator(".you").last
        expect(mine).to_contain_text("A #tool for *all*.")

    def test_what_is_being_typed_survives_news(self, drafted):
        box = drafted.get_by_label("Message to Claude")
        box.fill("Half a thou")
        press(drafted, "LaTeX")
        expect(
            drafted.get_by_role("button", name="LaTeX", exact=True)
        ).to_have_attribute("aria-pressed", "true")
        expect(box).to_have_value("Half a thou")

    def test_unsent_words_wait_for_the_person_to_come_back(self, drafted):
        drafted.get_by_label("Message to Claude").fill("Half a thou")
        press(drafted, "← Cover")
        drafted.goto(drafted.url.split("#")[0] + "#offers")
        drafted.get_by_label("The offer", exact=True).fill("Half a posting")
        drafted.goto(drafted.url.split("#")[0] + "#applications")
        drafted.goto(drafted.url.split("#")[0] + "#offers")
        expect(drafted.get_by_label("The offer", exact=True)).to_have_value(
            "Half a posting"
        )
        drafted.get_by_role("button", name="Engineer, Acme").first.click()
        expect(drafted.get_by_label("Message to Claude")).to_have_value("Half a thou")

    def test_an_offer_is_shown_and_never_run(self, enter):
        page = enter()
        add_offer(page, OFFER + "\n<img src=x onerror=alert(1)><b>Bold</b>")
        turn_to(page, "Offer")
        page.get_by_text("The offer as you pasted it").click()
        expect(sheet(page)).to_contain_text("<b>Bold</b>")
        expect(sheet(page).locator("img, b")).to_have_count(0)


class TestChangingByHand:
    def test_a_statement_is_swapped_for_one_found_by_its_words(self, drafted):
        turn_to(drafted, "Content")
        line = sheet(drafted).get_by_role("listitem").filter(has_text="Improved recall")
        line.get_by_role("button", name="Swap").click()
        drafted.get_by_label("Search your CV").fill("daily runs")
        press(drafted, "Use this: It runs daily.")
        expect(sheet(drafted)).to_contain_text("It runs daily.")
        expect(sheet(drafted)).not_to_contain_text("Improved recall")

    def test_a_figure_without_a_source_is_refused_with_the_reason(
        self, drafted, script_errors
    ):
        turn_to(drafted, "Content")
        sheet(drafted).get_by_role("button", name="Edit").first.click()
        drafted.get_by_label("Your words").fill("Led 40 people.")
        press(drafted, "Save")
        expect(drafted.get_by_role("status")).to_contain_text("40: not in what")
        expect(drafted.get_by_role("dialog")).to_be_visible()
        # The browser notes the refusal on its console, as it should.
        assert "409" in script_errors.pop()

    def test_words_being_typed_survive_a_change_of_the_cv(self, drafted):
        turn_to(drafted, "Content")
        sheet(drafted).get_by_role("button", name="Edit").first.click()
        drafted.get_by_label("Your words").fill("Builds tools.")
        in_another_tab(drafted, "undo", on=2)
        expect(sheet(drafted)).not_to_contain_text(NEW_WORDS)
        press(drafted, "Save")
        expect(drafted.get_by_role("alert")).to_contain_text("Save again")
        expect(drafted.get_by_label("Your words")).to_have_value("Builds tools.")
        press(drafted, "Save")
        expect(sheet(drafted)).to_contain_text("Builds tools.")

    def test_a_drawer_closes_on_escape_and_gives_the_focus_back(self, drafted):
        turn_to(drafted, "Content")
        swap = sheet(drafted).get_by_role("button", name="Swap").first
        swap.click()
        expect(drafted.get_by_label("Search your CV")).to_be_focused()
        drafted.keyboard.press("Escape")
        expect(swap).to_be_focused()

    def test_arrow_keys_turn_the_sheets(self, drafted):
        drafted.get_by_role("tab", name="Pages").focus()
        drafted.keyboard.press("ArrowRight")
        content = drafted.get_by_role("tab", name="Content")
        expect(content).to_have_attribute("aria-selected", "true")
        expect(content).to_be_focused()


def in_another_tab(page: Page, what: str, **details) -> None:
    """The same command from somewhere else, while this page stands as it is."""
    page.evaluate(
        "([body]) => fetch(`/api/offers/${location.hash.split('/')[1]}`,"
        " { method: 'POST', body: JSON.stringify(body) })",
        [{"do": what, **details}],
    )


def complaints(page: Page) -> str:
    rules = {"runOnly": {"type": "tag", "values": list(RULE_SETS)}}
    found = Axe().run(page, options=rules)
    return found.generate_report() if found.violations_count else ""


@pytest.mark.parametrize("window", [DESKTOP, PHONE], ids=lambda w: w.name)
class TestForEveryone:
    @pytest.mark.parametrize("tab", TABS)
    def test_a_sheet_of_the_desk(self, enter, window, tab):
        page = enter(window)
        draft(page)
        turn_to(page, tab)
        expect(sheet(page).locator(":scope > *").first).to_be_visible()
        assert complaints(page) == ""
        assert_nothing_runs_off_the_side(page)

    @pytest.mark.parametrize("name", ["cover", "offers", "applications"])
    def test_a_sheet_around_it(self, enter, room, window, name):
        page = enter(window)
        draft(page)
        page.goto(f"{room.origin}/#{name}")
        expect(page.get_by_role("heading", level=1)).to_be_visible()
        assert complaints(page) == ""
        assert_nothing_runs_off_the_side(page)

    def test_a_drawer(self, enter, window):
        page = enter(window)
        draft(page)
        turn_to(page, "Content")
        sheet(page).get_by_role("button", name="Swap").first.click()
        assert complaints(page) == ""


def assert_nothing_runs_off_the_side(page: Page) -> None:
    beyond = page.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    assert beyond <= 0, f"the page is {beyond}px wider than the window"
