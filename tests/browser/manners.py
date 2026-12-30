"""What every sheet of the control center owes to whoever uses it."""

from __future__ import annotations

from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Page

from tests.browser.test_accessibility import RULE_SETS


def complaints(page: Page) -> str:
    rules = {"runOnly": {"type": "tag", "values": list(RULE_SETS)}}
    found = Axe().run(page, options=rules)
    return found.generate_report() if found.violations_count else ""


def assert_nothing_runs_off_the_side(page: Page) -> None:
    beyond = page.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    assert beyond <= 0, f"the page is {beyond}px wider than the window"
