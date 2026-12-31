"""Tests for the Nested squares look: what only that theme promises.

The rules every theme keeps are in test_html_themes.py. Here: one colour
family with each level lighter than the one before it, an overview whose
rows fill their twelve columns whatever the number of tiles and whose first
tiles are its widest, tiles that are spanned and never placed, a trail whose
parts keep their room, a name cut to its column, text set to be read, and
motion at the pace of an interface.

The stylesheet and the effects are read as text. That shows what they
declare, with the cascade worked out for the selectors named here. It cannot
show what a browser paints, nor that an effect runs: those need a browser.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from itertools import pairwise

import pytest

from cv_forge.render.environment import TEMPLATES_DIR
from tests.support.html_page import entries
from tests.support.html_page_data import page_holding
from tests.support.html_styles import (
    declarations,
    screen_rules,
    selectors,
    theme_scope,
    theme_tokens,
)

THEME = "squares"
# Read without its comments: a note of the template may hold any character.
STYLES = re.sub(
    r"/\*.*?\*/",
    "",
    (TEMPLATES_DIR / f"_theme_{THEME}.css.j2").read_text(),
    flags=re.DOTALL,
)
TOKENS = theme_tokens(STYLES, THEME)
EFFECTS = (TEMPLATES_DIR / f"_theme_{THEME}.js.j2").read_text()

# The family every section field belongs to, in OKLCH.
FAMILY_LIGHTNESS = 0.74
FAMILY_CHROMA = 0.15
# An sRGB value has 256 steps a channel: a color read back from its hex is
# this close to the one that was converted.
ROUNDING = 0.01
HUE_ROUNDING = 2.0

# Columns of the overview, the widths at which its rows change shape, and
# the tiles a whole row holds at each.
COLUMNS = 12
WIDTHS = {"phone": 390, "tablet": 820, "desktop": 1440}
TILES_A_ROW = {"phone": 1, "tablet": 2, "desktop": 3}
# Twice the rhythm of its rows, so every place in it is tried as a last row.
MOST_TILES = 18

# Seconds: what moves at a reader's click moves at the pace of an interface.
QUICKEST, SLOWEST = 0.15, 0.45

# The steps of one hue: a tile's field, then the panel it opens, level by level.
FIELD_STEPS = (1, 3, 5)
PANEL_STEPS = (2, 4, 6)
DEFAULT_HUE_RULE = '.entry[data-level="1"]'


# --- Colour, read back from the tokens ---


def oklch(color: str) -> tuple[float, float, float]:
    """Lightness, chroma and hue (degrees) of a ``#rrggbb`` color."""
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    )
    long = (0.4122214708 * red + 0.5363325363 * green + 0.0514459929 * blue) ** (1 / 3)
    medium = (0.2119034982 * red + 0.6806995451 * green + 0.1073969566 * blue) ** (
        1 / 3
    )
    short = (0.0883024619 * red + 0.2817188376 * green + 0.6299787005 * blue) ** (1 / 3)
    lightness = 0.2104542553 * long + 0.7936177850 * medium - 0.0040720468 * short
    a = 1.9779984951 * long - 2.4285922050 * medium + 0.4505937099 * short
    b = 0.0259040371 * long + 0.7827717662 * medium - 0.8086757660 * short
    return lightness, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def steps_of(hue: str) -> dict[int, str]:
    """Step -> color, for every step the theme declares of one *hue*."""
    found = (re.fullmatch(rf"surface-{hue}-(\d)", name) for name in TOKENS)
    return {int(m.group(1)): TOKENS[m.group(0)] for m in found if m}


HUES = sorted(
    {m.group(1) for m in map(re.compile(r"surface-(\d+)-1").fullmatch, TOKENS) if m}
)
DEEP_HUES = [
    hue for hue in HUES if len(steps_of(hue)) == len(FIELD_STEPS + PANEL_STEPS)
]


class TestColourFamily:
    def test_theme_has_several_hues_and_two_that_go_three_levels_deep(self):
        # Experience and research open three levels: each needs all six steps.
        assert len(HUES) >= 5 and len(DEEP_HUES) >= 2

    @pytest.mark.parametrize("hue", HUES)
    def test_section_field_keeps_the_lightness_and_chroma_of_the_family(self, hue):
        lightness, chroma, _ = oklch(steps_of(hue)[1])
        assert lightness == pytest.approx(FAMILY_LIGHTNESS, abs=ROUNDING)
        assert chroma == pytest.approx(FAMILY_CHROMA, abs=ROUNDING)

    @pytest.mark.parametrize("hue", HUES)
    def test_section_field_is_the_hue_its_token_names(self, hue):
        _, _, measured = oklch(steps_of(hue)[1])
        assert measured == pytest.approx(float(hue), abs=HUE_ROUNDING)

    @pytest.mark.parametrize("hue", HUES)
    def test_each_panel_is_lighter_than_the_field_that_opens_it(self, hue):
        steps = steps_of(hue)
        pairs = [
            (f, p) for f, p in zip(FIELD_STEPS, PANEL_STEPS, strict=True) if p in steps
        ]
        darker = [(f, p) for f, p in pairs if oklch(steps[p])[0] <= oklch(steps[f])[0]]
        assert pairs and darker == []

    @pytest.mark.parametrize("hue", DEEP_HUES)
    def test_each_level_inward_is_lighter_than_the_one_before(self, hue):
        steps = steps_of(hue)
        fields = [oklch(steps[step])[0] for step in FIELD_STEPS]
        panels = [oklch(steps[step])[0] for step in PANEL_STEPS]
        assert fields == sorted(fields) and panels == sorted(panels)


# --- Which field and emblem a section gets ---


def rules_naming(section_id: str) -> list[str]:
    """Declarations of every rule that selects the tile of *section_id*."""
    named = re.compile(rf"#{section_id}\b")
    return [body for selector, body in screen_rules(STYLES) if named.search(selector)]


def hue_of(section_id: str) -> str:
    """The hue a tile's field is drawn in: its own rule's, or the default."""
    (default,) = [
        body
        for selector, body in screen_rules(STYLES)
        if selector.endswith(DEFAULT_HUE_RULE) and "--f1" in body
    ]
    own = [body for body in rules_naming(section_id) if "--f1" in body]
    (hue,) = re.findall(r"--f1:\s*var\(--surface-(\d+)-1\)", (own or [default])[-1])
    return hue


@pytest.fixture
def section_ids(minimal_resume, minimal_semantics) -> list[str]:
    """The id of every tile, from a page that has every section."""
    full, _ = page_holding("", minimal_resume, minimal_semantics, enrich=True)
    return [tile.attributes["id"] for tile in entries(full, level=1)]


class TestSections:
    def test_every_section_has_its_emblem(self, section_ids):
        without = [
            section
            for section in section_ids
            if not any("--emblem" in body for body in rules_naming(section))
        ]
        assert section_ids and without == []

    def test_every_section_field_is_a_hue_the_theme_declares(self, section_ids):
        assert [s for s in section_ids if hue_of(s) not in HUES] == []

    def test_no_two_sections_in_a_row_share_a_field(self, section_ids):
        # In one column a tile touches the one before it and the one after.
        hues = [hue_of(section) for section in section_ids]
        assert [pair for pair in pairwise(hues) if pair[0] == pair[1]] == []


# --- The rows of the overview ---

_MEDIA = re.compile(r"@media\s*([^{]+)\{")
_TILE = re.compile(rf'^:root\[data-theme="{THEME}"\] \.overview > (\S+)$')
_NTH = re.compile(r":nth-(last-)?child\(([^)]+)\)")


@dataclass(frozen=True)
class TileRule:
    """One rule that sizes a tile of the overview, by its position alone."""

    conditions: tuple[str, ...]
    values: dict[str, int]

    @property
    def specificity(self) -> int:
        return len(self.conditions)

    def selects(self, position: int, count: int) -> bool:
        return all(_holds(c, position, count) for c in self.conditions)


def _nth(formula: str, position: int) -> bool:
    """Whether *position* (from 1) matches an ``an+b`` formula."""
    if formula in ("odd", "even"):
        return position % 2 == (formula == "odd")
    step, cycle, offset = formula.replace(" ", "").partition("n")
    if not cycle:
        return position == int(step)
    step, offset = int(step or 1), int(offset or 0)
    return position >= offset and (position - offset) % step == 0


def _holds(condition: str, position: int, count: int) -> bool:
    """Whether the tile at *position* of *count* meets one condition of a rule."""
    if condition == ".entry":
        return True
    if condition == ":first-child":
        return position == 1
    if condition == ":last-child":
        return position == count
    ((from_the_end, formula),) = _NTH.findall(condition)
    return _nth(formula, count - position + 1 if from_the_end else position)


def _applies(query: str, width: int) -> bool:
    """Whether a media query holds in a window *width* pixels wide.

    The window is of an ordinary height: a query that asks about height is
    for the very short one, and does not hold.
    """
    if "height" in query:
        return False
    floors = [int(n) for n in re.findall(r"min-width:\s*(\d+)px", query)]
    ceilings = [int(n) for n in re.findall(r"max-width:\s*(\d+)px", query)]
    return all(width >= n for n in floors) and all(width <= n for n in ceilings)


def _blocks_at(width: int) -> str:
    """The stylesheet as a screen *width* pixels wide applies it, in order."""
    kept, position = [], 0
    for query in _MEDIA.finditer(STYLES):
        depth, end = 1, query.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(STYLES[end], 0)
            end += 1
        kept.append(STYLES[position : query.start()])
        if _applies(query.group(1), width):
            kept.append(STYLES[query.end() : end - 1])
        position = end
    return "".join([*kept, STYLES[position:]])


def tile_rules(width: int) -> list[TileRule]:
    """The rules that size a tile by position, as they apply at *width*."""
    rules = []
    for selector, body in screen_rules(_blocks_at(width)):
        tile = _TILE.match(selector)
        sizes = {
            name.lstrip("-"): int(value)
            for name, value in declarations(body)
            if name in ("--span", "--to-end", "--to-start")
        }
        if tile and sizes and ":has" not in selector and ":where" not in selector:
            conditions = re.findall(r"\.entry|:[a-z-]+(?:\([^)]*\))?", tile.group(1))
            rules.append(TileRule(tuple(conditions), sizes))
    return rules


def sizes_of(position: int, count: int, width: int) -> dict[str, int]:
    """span, to-end and to-start of one tile, with the cascade worked out."""
    sizes: dict[str, int] = {}
    matching = [r for r in tile_rules(width) if r.selects(position, count)]
    for rule in sorted(matching, key=lambda rule: rule.specificity):
        sizes.update(rule.values)
    return sizes


def rows(count: int, width: int) -> list[list[dict[str, int]]]:
    """The tiles of an overview of *count*, row by row, as the grid places them."""
    placed: list[list[dict[str, int]]] = [[]]
    for position in range(1, count + 1):
        tile = sizes_of(position, count, width)
        if sum(t["span"] for t in placed[-1]) + tile["span"] > COLUMNS:
            placed.append([])
        placed[-1].append(tile)
    return placed


def misjudged(placed: list[list[dict[str, int]]]) -> list[tuple[str, dict[str, int]]]:
    """Tiles whose span beside an open neighbour would not fill their row.

    When the tile after it opens, a tile runs on to the end of its row
    (to-end); when the tile before it opens, it runs back to the start
    (to-start). The first only matters to a tile that has one after it in
    its row, the second to a tile that has one before it.
    """
    wrong = []
    for row in placed:
        before = 0
        for tile in row:
            has_one_after = before + tile["span"] < COLUMNS
            if has_one_after and tile["to-end"] != COLUMNS - before:
                wrong.append(("to-end", tile))
            if before and tile["to-start"] != before + tile["span"]:
                wrong.append(("to-start", tile))
            before += tile["span"]
    return wrong


OVERVIEWS = [
    pytest.param(count, width, id=f"{count} tiles, {name}")
    for name, width in WIDTHS.items()
    for count in range(1, MOST_TILES + 1)
]
LAID_OUT = [
    pytest.param(count, name, id=f"{count} tiles, {name}")
    for name in WIDTHS
    for count in range(1, MOST_TILES + 1)
]


class TestOverviewRows:
    @pytest.mark.parametrize(("count", "width"), OVERVIEWS)
    def test_every_row_fills_the_twelve_columns(self, count, width):
        widths = [sum(tile["span"] for tile in row) for row in rows(count, width)]
        assert widths == [COLUMNS] * len(widths)

    @pytest.mark.parametrize(("count", "width"), OVERVIEWS)
    def test_tile_beside_an_open_one_takes_exactly_the_columns_left(self, count, width):
        assert misjudged(rows(count, width)) == []

    def test_eleven_tiles_fit_four_rows_on_a_desktop(self):
        # The whole CV at a glance: little more than one screen of tiles.
        assert [len(row) for row in rows(11, WIDTHS["desktop"])] == [2, 3, 3, 3]

    @pytest.mark.parametrize(("count", "view"), LAID_OUT)
    def test_tiles_left_over_lead_the_overview(self, count, view):
        # The sections come weightiest first. A row short of tiles has the
        # widest ones, so it is the first row and never the last.
        placed = rows(count, WIDTHS[view])
        later = [len(row) for row in placed[1:]]
        assert later == [TILES_A_ROW[view]] * len(later)

    @pytest.mark.parametrize(("count", "view"), LAID_OUT)
    def test_no_tile_is_wider_than_the_widest_of_the_first_row(self, count, view):
        first, *later = rows(count, WIDTHS[view])
        widest = max(tile["span"] for tile in first)
        assert [t for row in later for t in row if t["span"] > widest] == []

    def test_tiles_are_spanned_and_never_placed(self):
        # A tile takes the next free columns, or a row of its own: it is never
        # sent to a line by number, which would let it leave its place.
        columns = [
            value
            for _, body in screen_rules(STYLES)
            for name, value in declarations(body)
            if name.startswith("grid-column")
        ]
        assert columns
        assert [v for v in columns if not re.fullmatch(r"span \S+|1 / -1", v)] == []


# --- What the theme declares for one selector ---


def styles_of(target: str, view: str = "desktop") -> dict[str, str]:
    """Declarations of the rules that name *target* alone, at one width.

    A later rule wins over an earlier one, as in the page: the theme gives
    a selector the same weight wherever it names it.
    """
    wanted = f"{theme_scope(THEME)} {target}"
    found: dict[str, str] = {}
    for prelude, body in screen_rules(_blocks_at(WIDTHS[view])):
        if wanted in selectors(prelude):
            found.update(declarations(body))
    return found


VIEWS = list(WIDTHS)


# --- The trail ---


class TestTrail:
    def test_message_takes_no_room_and_no_click(self):
        # It arrives beside the buttons a reader is pressing: it may not move
        # one, nor lie between the pointer and the page.
        message = styles_of(".trail-status")
        assert message["position"] == "absolute"
        assert message["pointer-events"] == "none"

    def test_count_keeps_its_room_when_it_has_nothing_to_say(self):
        count = styles_of(".trail-count")
        assert count["flex"] == "none" and "min-width" in count

    @pytest.mark.parametrize("view", VIEWS)
    def test_path_keeps_one_height_and_cuts_what_it_cannot_hold(self, view):
        # The path comes and goes as the reader scrolls: the trail may not
        # grow for it, and a long path may not run over the buttons.
        path = styles_of(".trail-path", view)
        assert re.fullmatch(r"\d+px", path["height"])
        assert path["overflow"] == "hidden"

    @pytest.mark.parametrize("view", ["tablet", "desktop"])
    def test_whole_trail_stays_where_the_index_shares_the_name_s_row(self, view):
        assert "top" not in styles_of(".trail", view)

    def test_only_the_name_leaves_with_the_page_on_a_phone(self):
        # The row that scrolls away is the first: the name has it to itself.
        assert styles_of(".trail", "phone")["top"].startswith("-")
        assert styles_of(".trail .trail-home", "phone")["grid-column"] == "1 / -1"

    def test_section_under_the_trail_is_marked_in_the_index(self):
        assert "background" in styles_of(".trail-index a[aria-current]")

    def test_index_link_draws_its_focus_ring_inside_itself(self):
        # The index cuts off whatever leaves its one line.
        assert styles_of(".trail-index a")["outline-offset"].startswith("-")


# --- The first screen ---


class TestFirstScreen:
    def test_name_is_sized_by_its_column_alone(self):
        # A floor or a ceiling in another unit lets the name outgrow the
        # column, and then it breaks inside its words.
        (size,) = re.findall(
            r"^\d+ (.+)/[\d.]+ var\(--font-display\)$", styles_of(".intro-name")["font"]
        )
        assert "var(--col)" in size
        assert re.search(r"clamp|rem|vw|px", size) is None

    @pytest.mark.parametrize("view", VIEWS)
    def test_column_of_the_name_is_read_off_the_first_screen(self, view):
        intro = styles_of(".intro", view)
        assert intro["container-type"] == "inline-size"
        assert "100cqw" in intro["--col"]

    def test_key_figure_never_shrinks_under_its_digits(self):
        assert styles_of(".key-figure-value")["flex"] == "none"

    def test_employers_of_the_career_line_look_like_links(self):
        assert "text-decoration" not in styles_of(".career-line a")


# --- Text to be read ---


class TestReading:
    def test_running_text_of_a_panel_keeps_a_measure(self):
        # In rem at the size of the page's text: 36rem is some 85 characters.
        measures = [
            (prelude, float(value.removesuffix("rem")))
            for prelude, body in screen_rules(STYLES)
            if ".entry-prose" in prelude and "#" not in prelude
            for name, value in declarations(body)
            if name == "max-width"
        ]
        assert measures
        assert [prelude for prelude, width in measures if width > 36] == []
        (prelude, _) = measures[0]
        assert ".outcomes" in prelude and ".spec dd" in prelude

    def test_running_text_is_no_smaller_than_the_page_s(self):
        smaller = [
            prelude
            for prelude, body in screen_rules(STYLES)
            if re.search(r"\.entry-prose|\.outcomes|\.spec dd", prelude)
            and "#" not in prelude
            and "font-size" in {name for name, _ in declarations(body)}
        ]
        assert smaller == []

    def test_tile_spreads_its_highlights_over_the_field_it_has(self):
        # Open or closed: a closed tile is widened when its neighbour opens.
        assert "auto-fit" in styles_of(".entry-highlights")["grid-template-columns"]


# --- Motion ---

_SECONDS = re.compile(r"(?<![\w.-])(\d*\.?\d+)s\b")


class TestMotion:
    def test_everything_the_stylesheet_moves_keeps_the_pace_of_an_interface(self):
        timed = [
            float(seconds)
            for _, body in screen_rules(STYLES)
            for name, value in declarations(body)
            if name in ("transition", "animation")
            for seconds in _SECONDS.findall(value)
        ]
        assert timed
        assert [t for t in timed if not QUICKEST <= t <= SLOWEST] == []

    def test_entrance_plays_only_as_the_page_arrives(self):
        # On a slow line the page is read before the effects load: nothing
        # in front of the reader is taken away to be played in.
        played = [
            line
            for line in EFFECTS.splitlines()
            if "playEntrance(" in line and "function" not in line
        ]
        assert played
        assert [line for line in played if "context.entrance" not in line] == []

    def test_corner_figure_waits_for_the_control_that_carries_it(self):
        # A whole tile may never be in a short window; its control is.
        (watched,) = re.findall(r"querySelectorAll\('(\.overview[^']+)'\)", EFFECTS)
        assert watched.endswith("> details > summary")
