"""No look breaks an accessibility rule that a machine can check."""

from __future__ import annotations

import pytest
from axe_playwright_python.sync_playwright import Axe

from tests.browser.reader import press_tool
from tests.browser.views import DESKTOP, PHONE, every_look

RULE_SETS = ("wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice")


@pytest.mark.parametrize("panels", ["closed", "all-open"])
@pytest.mark.parametrize("window", [DESKTOP, PHONE], ids=lambda w: w.name)
@every_look
def test_axe_finds_no_violation(visit, look, window, panels):
    # Still: a colour measured half way through a fade is no colour of the page.
    page = visit(look, window, reduced_motion="reduce")
    if panels == "all-open":
        press_tool(page, "open-all")

    results = Axe().run(
        page, options={"runOnly": {"type": "tag", "values": list(RULE_SETS)}}
    )

    assert results.violations_count == 0, results.generate_report()
