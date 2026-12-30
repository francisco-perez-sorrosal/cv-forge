"""Fixtures of the browser suite: one served page, one browser, a fresh context
per test, and no script error left unnoticed.

`tests/conftest.py` leaves this directory out of a run that does not name it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from playwright.sync_api import (
    BrowserContext,
    ConsoleMessage,
    Error,
    Page,
    sync_playwright,
)

from tests.browser.control_room import Room, control_room
from tests.browser.reader import CLOCK_START, come_to_rest
from tests.browser.site import Site, served, write_site
from tests.browser.views import DESKTOP, Window

INSTALL_COMMAND = "pixi run -e dev playwright install chromium"


def pytest_sessionstart(session: pytest.Session) -> None:
    """Without Chromium the run stops before any test and says how to get it.

    Checked once, in the process that was started: a parallel worker that gives
    up takes its message down with it.
    """
    if hasattr(session.config, "workerinput"):
        return
    channel = session.config.getoption("--browser-channel")
    with sync_playwright() as playwright:
        try:
            playwright.chromium.launch(channel=channel).close()
        except Error as failure:
            if "Executable doesn't exist" not in failure.message:
                raise
            pytest.exit(
                "The browser suite needs Chromium, which is not installed. "
                f"Install it once with:\n\n    {INSTALL_COMMAND}\n",
                returncode=1,
            )


@pytest.fixture(scope="session")
def site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Site]:
    root = tmp_path_factory.mktemp("site")
    write_site(root)
    with served(root) as running:
        yield running


@pytest.fixture
def script_errors() -> list[str]:
    return []


@pytest.fixture(autouse=True)
def _no_script_errors(script_errors: list[str]) -> Iterator[None]:
    """Every test fails if the page threw or logged an error while it ran."""
    yield
    assert not script_errors, "the page reported errors:\n" + "\n".join(script_errors)


def _watch(context: BrowserContext, errors: list[str]) -> None:
    def note(message: ConsoleMessage) -> None:
        if message.type != "error":
            return
        # The copy without its files is expected to find none of them.
        if message.text.startswith("Failed to load resource") and (
            "/bare/assets/" in message.location.get("url", "")
        ):
            return
        errors.append(f"console: {message.text} {message.location.get('url', '')}")

    context.on("console", note)
    context.on("weberror", lambda thrown: errors.append(f"uncaught: {thrown.error}"))


@pytest.fixture
def watched_context(
    new_context, script_errors: list[str]
) -> Callable[..., BrowserContext]:
    """A fresh browser context whose script errors fail the test."""

    def open_context(**options) -> BrowserContext:
        context = new_context(**options)
        _watch(context, script_errors)
        return context

    return open_context


@pytest.fixture
def visit(watched_context, site: Site) -> Callable[..., Page]:
    """Open the page as one visitor would, and wait until it has come to rest.

    Every visit states its motion preference: the machine running the suite may
    ask for less motion system-wide.
    """

    def open_page(
        look: str | None = "markup",
        window: Window = DESKTOP,
        *,
        assets: bool = True,
        query: str = "",
        at: str = "",
        reduced_motion: str = "no-preference",
        script: bool = True,
        setup: str = "",
        clock: bool = False,
    ) -> Page:
        context = watched_context(
            viewport=window.viewport,
            reduced_motion=reduced_motion,
            java_script_enabled=script,
        )
        if setup:
            context.add_init_script(setup)
        page = context.new_page()
        if clock:
            page.clock.install(time=CLOCK_START)
        page.goto(site.address(look, assets=assets, query=query, at=at))
        # A faked clock fakes `performance` too, which `come_to_rest` reads.
        if script and not clock:
            come_to_rest(page)
        return page

    return open_page


# --- The control center ---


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
