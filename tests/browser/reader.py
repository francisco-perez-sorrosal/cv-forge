"""What a reader does on the page, and what they can then see.

Nothing here waits for a length of time. `come_to_rest` waits for the page to
say it has finished: no morph, no scroll being held, nothing animating, no
script or font still on its way, and the same scroll position over several
frames.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from playwright.sync_api import Page

# When a faked clock starts, and how far on it is safe to stop it.
CLOCK_START = datetime(2030, 1, 1)
CLOCK_STOP = CLOCK_START + timedelta(hours=1)
# Frames the page must hold still for.
RESTING_FRAMES = 8

_AT_REST = """(frames) => {
  const root = document.documentElement;
  const busy =
    !!document.querySelector('[data-morphing]') ||
    root.hasAttribute('data-settling') ||
    document.fonts.status !== 'loaded' ||
    [...document.scripts].some((s) => s.src && !performance.getEntriesByName(s.src).length) ||
    document.getAnimations().some((a) => a.pending || a.playState === 'running') ||
    (!!window.gsap && window.gsap.globalTimeline.getChildren().some((t) => t.isActive()));
  const now = [scrollX, scrollY, root.scrollHeight].join(' ');
  const rest = window.__rest || (window.__rest = { seen: '', still: 0 });
  rest.still = !busy && now === rest.seen ? rest.still + 1 : 0;
  rest.seen = now;
  return rest.still >= frames;
}"""


def come_to_rest(page: Page) -> None:
    page.evaluate("() => { delete window.__rest; }")
    page.wait_for_function(_AT_REST, arg=RESTING_FRAMES, polling="raf")


# --- Panels ---


def click_where_it_is(page: Page, selector: str) -> None:
    """A mouse click on what is already in the window, scrolling nothing.

    Playwright's own click first scrolls a control of the sticky trail to where
    it would lie unstuck, which moves the reader before the page can act.
    """
    box = page.locator(selector).bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)


def control(entry_id: str) -> str:
    return f"#{entry_id} > details > summary"


def click_control(page: Page, entry_id: str) -> None:
    """A real mouse click on the control that opens or closes an entry."""
    page.locator(control(entry_id)).click()
    come_to_rest(page)


def open_entries(page: Page, *entry_ids: str) -> None:
    """Click open each entry in turn, outermost first."""
    for entry_id in entry_ids:
        click_control(page, entry_id)


def press_key_on(page: Page, selector: str, key: str = "Enter") -> None:
    """Press a key on a control, reached without moving the page."""
    page.eval_on_selector(selector, "el => el.focus({ preventScroll: true })")
    page.keyboard.press(key)
    come_to_rest(page)


def is_open(page: Page, entry_id: str) -> bool:
    return page.eval_on_selector(f"#{entry_id} > details", "panel => panel.open")


def open_states(page: Page, *entry_ids: str) -> list[bool]:
    return [is_open(page, entry_id) for entry_id in entry_ids]


def panel_counts(page: Page) -> dict[str, int]:
    return page.evaluate(
        """() => ({
          panels: document.querySelectorAll('.entry > details').length,
          open: document.querySelectorAll('.entry > details[open]').length,
        })"""
    )


# --- The trail's tools ---


def tool(action: str) -> str:
    return f'button[data-action="{action}"]'


def press_tool(page: Page, action: str) -> None:
    """Click `open-all`, `close-all` or `shuffle` in the trail."""
    click_where_it_is(page, tool(action))
    come_to_rest(page)


def look_of(page: Page) -> str:
    return page.evaluate("() => document.documentElement.dataset.theme")


def change_look(page: Page) -> None:
    """Press "Change look" and wait for the new look to be drawn."""
    before = look_of(page)
    click_where_it_is(page, tool("shuffle"))
    page.wait_for_function(
        "look => document.documentElement.dataset.theme !== look", arg=before
    )
    come_to_rest(page)


# --- Where things are ---


def scroll_y(page: Page) -> float:
    return page.evaluate("() => window.scrollY")


def top_of(page: Page, selector: str) -> float:
    return page.eval_on_selector(selector, "el => el.getBoundingClientRect().top")


def scroll_to(page: Page, selector: str, top: float) -> None:
    """Scroll, at once, until the element is `top` px down the window."""
    page.eval_on_selector(
        selector,
        """(el, top) => window.scrollBy({
          top: el.getBoundingClientRect().top - top, behavior: 'instant' })""",
        top,
    )
    come_to_rest(page)


def roof(page: Page) -> float:
    """What the look keeps for its trail at the top of the window, in px."""
    return page.evaluate(
        "() => parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0"
    )


def reading_line(page: Page) -> float:
    """The line a quarter of the way down what the trail leaves of the window."""
    top = roof(page)
    return top + (page.viewport_size["height"] - top) / 4


def scroll_to_reading_line(page: Page, selector: str) -> None:
    """Scroll until the element lies across the reader's line."""
    scroll_to(page, selector, reading_line(page) - 4)


# The smallest thing lying across the reader's line: what a reader is reading,
# and what the page promises to hold still.
_MARK_ANCHOR = """(line) => {
  document.querySelector('[data-test-anchor]')?.removeAttribute('data-test-anchor');
  const content = (el) => el.getClientRects().length && !/^(svg|canvas)$/i.test(el.tagName)
    && el.getAttribute('aria-hidden') !== 'true' && el.getBoundingClientRect().bottom > line;
  let anchor = document.querySelector('main');
  for (let inner = anchor; inner; inner = [...anchor.children].find(content)) anchor = inner;
  anchor.setAttribute('data-test-anchor', '');
  const within = anchor.closest('.entry');
  return { top: anchor.getBoundingClientRect().top,
    what: `${within ? within.id : 'main'} ${anchor.tagName.toLowerCase()}` };
}"""


def drift_of_reading_place(page: Page, act: Callable[[], None]) -> tuple[str, float]:
    """What the reader was reading, and how far `act` moved it, in px.

    Infinity says it is no longer shown at all.
    """
    before = page.evaluate(_MARK_ANCHOR, reading_line(page))
    act()
    after = page.evaluate(
        """() => {
          const anchor = document.querySelector('[data-test-anchor]');
          return anchor && anchor.getClientRects().length
            ? anchor.getBoundingClientRect().top : null;
        }"""
    )
    drift = float("inf") if after is None else after - before["top"]
    return before["what"], drift


def room_for_entry(page: Page, entry_id: str) -> dict[str, float]:
    """An entry's top against the part of the window a reader can see."""
    return page.eval_on_selector(
        f"#{entry_id}",
        """(entry) => {
          const style = getComputedStyle(document.documentElement);
          const strip = [...document.querySelectorAll('.trail, .trail-tools')]
            .map((el) => el.getBoundingClientRect())
            .filter((box) => box.height && box.top <= 1)
            .reduce((low, box) => Math.max(low, box.bottom), 0);
          return {
            top: entry.getBoundingClientRect().top,
            below: Math.min(strip, 200),
            above: innerHeight - (parseFloat(style.scrollPaddingBottom) || 0),
          };
        }""",
    )


# --- The trail ---


def trail_path(page: Page) -> list[str]:
    return page.locator(".trail-path a").all_text_contents()


def marked(page: Page) -> list[str]:
    """Ids of what an address or a link has marked as pointed at."""
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-target]')].map((el) => el.id)"
    )


def sideways_overflow(page: Page) -> int:
    return page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
