"""Tests for what the "markup" theme alone must keep.

The theme's red pen exists twice. Its effects draw each mark with Rough.js,
and its styles carry a picture of the same mark for a page whose script draws
none. These tests hold the two files to each other and to the shared markup,
as text: the state each side names, the shapes that have a place to be drawn
in, the color of the pictures, the classes the effects look for.

That a mark is drawn, follows the layout and is removed when the theme leaves
needs a browser, and is not shown here.
"""

from __future__ import annotations

import re

from cv_forge.render.environment import TEMPLATES_DIR
from tests.support.html_page import not_among
from tests.support.html_styles import (
    declarations,
    screen_rules,
    selectors,
    theme_tokens,
)

THEME_ID = "markup"
STYLES = (TEMPLATES_DIR / f"_theme_{THEME_ID}.css.j2").read_text()
EFFECTS = (TEMPLATES_DIR / f"_theme_{THEME_ID}.js.j2").read_text()

# Words a theme may write on the page by itself: they name controls and
# states, never the person.
INTERFACE_WORDS = [
    "open",
    "close",
    "start here",
    "Nothing open yet",
]


def pen_states_set_by_effects() -> list[str]:
    """Every value the effects give `data-pen` on the root."""
    (assignment,) = re.findall(r"setAttribute\('data-pen',([^)]*)\)", EFFECTS)
    return sorted(re.findall(r"'(\w+)'", assignment))


def pen_states_read_by_styles() -> list[str]:
    return sorted(set(re.findall(r'\[data-pen="(\w+)"\]', STYLES)))


def shapes_drawn_by_effects() -> list[str]:
    """The names under which the effects know how to draw a mark."""
    return re.findall(r"^\s+(\w+): function \(pen, w, h, look\)", EFFECTS, re.MULTILINE)


def shapes_placed_by_styles() -> list[str]:
    return re.findall(r'\[data-pen-mark="(\w+)"\]', STYLES)


def pen_pictures() -> dict[str, str]:
    """Token name -> picture, for every pen mark the styles carry."""
    return dict(re.findall(r'--(pen-\w+): url\("([^"]+)"\)', STYLES))


def pen_seconds() -> dict[str, float]:
    """The times the effects give the pen, by name."""
    timed = re.findall(r"var (DRAW|START|SPAN) = ([\d.]+);", EFFECTS)
    return {name: float(seconds) for name, seconds in timed}


def classes_effects_look_for() -> list[str]:
    """Every class named in a selector the effects hand to the page."""
    literals = re.findall(r"'([^']*)'", EFFECTS)
    named = re.findall(r"(?:^|[\s,>+~(])\.([a-z][a-z-]*)", "\n".join(literals))
    return sorted(set(named))


def classes_the_page_can_carry() -> list[str]:
    """Every class the shared templates can put on an element."""
    markup = "".join(path.read_text() for path in TEMPLATES_DIR.glob("*.html.j2"))
    return [
        name
        for group in re.findall(r'class="([^"]*)"', markup)
        for name in group.split()
    ]


def words_written_by_styles() -> list[str]:
    """Generated content that reads as words, not as a separator or a blank."""
    written = re.findall(r'content:\s*"([^"]*)"', STYLES)
    return [text for text in written if re.search(r"[A-Za-z]{2,}", text)]


def rules_for(part: str) -> list[tuple[str, dict[str, str]]]:
    """(selector, declarations) of every rule with a selector ending in *part*.

    At any width: a rule inside a media query counts like any other.
    """
    return [
        (selector, dict(declarations(body)))
        for prelude, body in screen_rules(STYLES)
        for selector in selectors(prelude)
        if selector.endswith(part)
    ]


def declared(part: str, name: str) -> list[str]:
    """Every value the styles give property *name* on *part*, at any width."""
    return [rule[name] for _, rule in rules_for(part) if name in rule]


class TestPenDrawnTwice:
    def test_effects_and_styles_name_the_same_pen_states(self):
        assert pen_states_set_by_effects() == pen_states_read_by_styles()

    def test_every_shape_the_effects_draw_has_a_place_in_the_styles(self):
        drawn = shapes_drawn_by_effects()
        assert drawn, "expected the effects to name the shapes they draw"
        assert not_among(drawn, shapes_placed_by_styles()) == []

    def test_pictures_are_drawn_in_the_color_of_the_pen(self):
        pen = theme_tokens(STYLES, THEME_ID)["pen"].lstrip("#")
        pictures = pen_pictures()
        assert sorted(pictures) == ["pen-bracket", "pen-circle", "pen-line"]
        strokes = {
            name: re.findall(r"stroke='%23([0-9a-f]{6})'", picture)
            for name, picture in pictures.items()
        }
        assert strokes == {name: [pen] for name in pictures}

    def test_pictures_give_way_once_the_effects_have_entered(self):
        switched_off = re.findall(r'\[data-pen="drawn"\] \{([^}]*)\}', STYLES)
        assert switched_off, "expected a rule for the drawn state"
        cleared = set(re.findall(r"--(pen-\w+): none", switched_off[0]))
        assert cleared == set(pen_pictures())


class TestPanels:
    def test_list_set_in_columns_keeps_the_gap_between_them(self):
        closing = {("gap", "0"), ("column-gap", "0")}
        closed = [
            prelude
            for prelude, body in screen_rules(STYLES)
            if ".rows" in prelude and declarations(body) & closing
        ]
        assert closed == []

    def test_rows_beside_a_taller_column_are_not_spread_over_its_height(self):
        assert declared(" .spec", "align-content") == ["start"]
        assert declared(" .outcomes", "align-content") == ["start"]

    def test_year_of_a_course_stands_on_the_line_of_its_first_course(self):
        assert declared(" .courses > div", "align-items") == ["baseline"]

    def test_patent_status_is_set_as_text_with_no_mark_on_it(self):
        set_on_status = {
            name
            for prelude, body in screen_rules(STYLES)
            if ".patent-status" in prelude
            for name, _ in declarations(body)
        }
        assert set_on_status & {"rotate", "border", "animation"} == set()


class TestPenKeepsPaceWithThePage:
    """The engine opens a panel in under half a second: the pen is part of it."""

    def test_marks_of_a_panel_are_done_well_within_a_second_of_the_click(self):
        pen = pen_seconds()
        assert pen["START"] + pen["SPAN"] <= 0.75

    def test_one_mark_fits_in_the_time_all_of_them_share(self):
        pen = pen_seconds()
        assert 0 < pen["DRAW"] <= pen["SPAN"]

    def test_pen_does_not_wait_for_the_morph_to_end(self):
        assert ".then(" not in EFFECTS


class TestSharedMarkup:
    def test_effects_look_only_for_classes_the_page_can_carry(self):
        looked_for = classes_effects_look_for()
        assert looked_for, "expected the effects to query the page by class"
        assert not_among(looked_for, classes_the_page_can_carry()) == []

    def test_styles_write_only_interface_words(self):
        assert not_among(words_written_by_styles(), INTERFACE_WORDS) == []

    def test_every_level_names_the_same_action_by_the_same_word(self):
        on_controls = {
            rule["content"].split('"')[1]
            for _, rule in rules_for("summary::after")
            if "content" in rule
        }
        assert on_controls == {"open", "close"}


class TestTrail:
    """The trail stays whole at the top of the window and never changes height."""

    def test_height_kept_clear_counts_the_links_and_the_tools(self):
        kept, *_ = declared(f'[data-theme="{THEME_ID}"]', "--trail-height")
        assert kept == "calc(var(--masthead-height) + var(--tools-height) + 1px)"

    def test_window_too_short_for_the_trail_has_it_in_the_page(self):
        _, *when_short = declared(f'[data-theme="{THEME_ID}"]', "--trail-height")
        assert when_short == ["0px"]
        assert declared(" .trail", "position") == ["static"]

    def test_tools_are_as_tall_as_the_height_kept_for_them(self):
        assert declared(" .trail-tools", "height") == ["var(--tools-height)"]

    def test_tools_never_wrap(self):
        assert declared(" .trail-tools", "display") == ["grid"]
        assert declared(" .trail-tools", "flex-wrap") == []

    def test_only_the_name_ever_scrolls_away(self):
        assert declared(" .trail", "top") == ["calc(0px - var(--masthead-height))"]

    def test_nothing_open_is_said_only_while_the_count_is_empty(self):
        (hint,) = [
            selector
            for selector, rule in rules_for("::before")
            if rule.get("content") == '"Nothing open yet"'
        ]
        assert hint.endswith(".trail-path:empty:has(+ .trail-count:empty)::before")

    def test_message_is_laid_out_of_the_row_of_controls(self):
        assert declared(" .trail-status", "position") == ["absolute"]

    def test_message_is_taken_down_by_the_page_alone(self):
        assert "trail-status" not in EFFECTS
        assert declared(" .trail-status", "transition") == []

    def test_no_level_of_the_path_is_cut_at_a_fixed_length(self):
        assert declared(" .trail-path a", "max-width") == ["none"]

    def test_level_open_now_is_not_the_first_of_a_long_path_to_give_way(self):
        (between,) = declared(" .trail-path li", "flex")
        (open_now,) = declared(" .trail-path li:last-child", "flex-shrink")
        assert float(between.split()[1]) > float(open_now)
