"""Tests for the looks of the public page and the script that runs it.

One document wears three themes. These tests hold what must stay true of
every one of them: its scope, its tokens and their contrast, what it may
load, and that it never reaches paper or moves a section.

The scripts are read here as text, never run. That shows what a script names
(the theme ids, the address parameters, the storage it guards, the files it
may fetch) and where it stands in the page. It cannot show that a pinned
theme wins, that the bag hands out every look before one returns, that a
blocked storage ends in a random draw, or that a panel opens, morphs or
closes: those need a browser.
"""

from __future__ import annotations

import gzip
import json
import re
import tomllib
from pathlib import Path

import pytest
import yaml

from cv_forge.render.environment import TEMPLATES_DIR
from cv_forge.render.html_themes import DEFAULT_THEME, SCRIPT_ASSETS, THEMES
from cv_forge.render.renderers import render_html
from tests.support.html_page import (
    elements,
    head_script,
    matching,
    not_among,
    own_assets,
    script,
    stylesheet,
    text_inside,
)
from tests.support.html_styles import (
    contrast,
    declarations,
    font_files,
    keyframes_named,
    print_rules,
    screen_rules,
    selectors,
    selectors_hidden,
    text_on_surface_pairs,
    theme_scope,
    theme_tokens,
    unguarded,
    unscoped,
)

REPOSITORY = Path(__file__).parents[1]
SITE_FILES = REPOSITORY / "deploy/site/static"
SITE_SETTINGS = REPOSITORY / "deploy/site/settings/config.toml"
PUBLISH_WORKFLOW = REPOSITORY / ".github/workflows/publish.yml"
ONE_YEAR_IN_SECONDS = 365 * 24 * 60 * 60
THEME_IDS = [theme.id for theme in THEMES]
AA_NORMAL_TEXT = 4.5

# Raw bytes: what a visitor's browser may fetch after the page, per theme.
DEFERRED_ASSETS_BUDGET = 250_000
PAGE_BUDGET = 260_000
COMPRESSED_PAGE_BUDGET = 60_000

# Tokens the base layer reads, which every theme must therefore set.
BASE_TOKENS = ("ground", "surface", "ink", "ink-soft", "accent", "line")

# Declarations that move an element away from its place in the markup. A
# theme never uses them: what a keyboard meets is what the eye meets.
REORDERING_PROPERTIES = frozenset({"order", "grid-row", "grid-row-start", "grid-area"})
REORDERING_VALUES = re.compile(r"\b(?:dense|row-reverse|column-reverse|wrap-reverse)\b")


def theme_styles(theme_id: str) -> str:
    return (TEMPLATES_DIR / f"_theme_{theme_id}.css.j2").read_text()


def theme_effects(theme_id: str) -> str:
    return (TEMPLATES_DIR / f"_theme_{theme_id}.js.j2").read_text()


def scripts_needed(theme_id: str) -> list[str]:
    """The scripts a theme's effects ask the page to load, by name."""
    (needs,) = re.findall(r"needs:\s*(\[[^\]]*\])", theme_effects(theme_id))
    return json.loads(needs.replace("'", '"'))


def deferred_files(theme_id: str) -> list[str]:
    """Every file a theme may fetch after the page: its scripts and its fonts."""
    scripts = [SCRIPT_ASSETS[name] for name in scripts_needed(theme_id)]
    return scripts + font_files(theme_styles(theme_id))


def theme_declarations(theme_id: str) -> list[tuple[str, str]]:
    rules = screen_rules(theme_styles(theme_id))
    return [pair for _, body in rules for pair in declarations(body)]


CONTRAST_PAIRS = [
    (theme_id, text, surface)
    for theme_id in THEME_IDS
    for text, surface in text_on_surface_pairs(
        theme_tokens(theme_styles(theme_id), theme_id)
    )
]
THEME_FILES = [
    (theme_id, path) for theme_id in THEME_IDS for path in deferred_files(theme_id)
]


# --- Which look a visit gets ---


class TestThemeChoice:
    def test_theme_ids_are_the_ones_readers_share(self):
        # Public: an id appears in addresses as ?theme=<id> and is never renamed.
        assert THEME_IDS == ["markup", "blueprint", "squares"]

    def test_page_is_rendered_in_the_default_theme(self, page):
        (root,) = elements(page, "html")
        assert root.attributes["data-theme"] == DEFAULT_THEME.id == "markup"

    def test_theme_is_chosen_before_the_stylesheet_is_read(self, page):
        in_head = [
            e.tag
            for e in page.elements
            if e.ancestors[-1:] and e.ancestors[-1].tag == "head"
        ]
        run = [tag for tag in in_head if tag in ("script", "style")]
        assert run == ["script", "script", "style"]

    def test_head_script_knows_exactly_the_theme_ids(self, page):
        (known,) = re.findall(r'\["[a-z", ]+\]', head_script(page))
        assert json.loads(known) == THEME_IDS

    @pytest.mark.parametrize(
        "reads",
        [
            pytest.param("parameter('theme')", id="the pinned theme"),
            pytest.param("parameter('motion') === 'on'", id="the motion override"),
            pytest.param("location.search", id="the address"),
        ],
    )
    def test_head_script_reads(self, page, reads):
        assert reads in head_script(page)

    def test_head_script_touches_storage_only_inside_a_guard(self, page):
        chooser = head_script(page)
        assert "localStorage" in chooser
        assert unguarded(chooser, "localStorage") == []

    def test_head_script_draws_at_random_when_storage_is_blocked(self, page):
        assert re.search(
            r"catch \(\w+\) \{\s*return pick\(themes\);", head_script(page)
        )

    def test_shuffle_control_sits_in_the_trail(self, page):
        (shuffle,) = [
            button
            for button in elements(page, "button")
            if button.attributes.get("data-action") == "shuffle"
        ]
        assert "trail" in [a.attributes.get("class") for a in shuffle.ancestors]

    def test_switch_is_announced_through_a_live_region(self, page):
        (status,) = matching(page, ".trail-status")
        assert status.attributes["role"] == "status"

    def test_switch_uses_a_view_transition_only_where_there_is_one(self, page):
        assert "if (document.startViewTransition && motionAllowed())" in script(page)

    def test_every_control_of_the_trail_has_its_action(self, page):
        asked = [
            button.attributes["data-action"]
            for button in elements(page, "button")
            if "data-action" in button.attributes
        ]
        wired = re.findall(r"'([a-z-]+)': function \(\)", script(page))
        assert asked == ["open-all", "close-all", "shuffle"]
        assert not_among(asked, wired) == []


# --- What every theme must keep ---


@pytest.mark.parametrize("theme_id", THEME_IDS)
class TestEveryTheme:
    def test_styles_select_the_page_only_under_the_theme(self, theme_id):
        assert unscoped(theme_styles(theme_id), theme_id) == []

    def test_animations_carry_the_name_of_the_theme(self, theme_id):
        named = keyframes_named(theme_styles(theme_id))
        assert [name for name in named if not name.startswith(f"{theme_id}-")] == []

    def test_sets_every_token_the_base_layer_reads(self, theme_id):
        tokens = theme_tokens(theme_styles(theme_id), theme_id)
        assert not_among(list(BASE_TOKENS), list(tokens)) == []

    def test_is_inlined_in_the_page_with_its_effects(self, theme_id, page):
        assert theme_scope(theme_id) in stylesheet(page)
        assert f"registerTheme('{theme_id}'," in script(page)

    def test_hides_no_content(self, theme_id):
        assert selectors_hidden(screen_rules(theme_styles(theme_id))) == []

    def test_never_moves_an_element_out_of_reading_order(self, theme_id):
        declared = theme_declarations(theme_id)
        moved = [name for name, _ in declared if name in REORDERING_PROPERTIES]
        reversed_ = [value for _, value in declared if REORDERING_VALUES.search(value)]
        assert moved + reversed_ == []

    def test_effects_ask_only_for_scripts_the_page_can_fetch(self, theme_id):
        assert not_among(scripts_needed(theme_id), list(SCRIPT_ASSETS)) == []

    def test_effects_register_once_under_the_theme_id(self, theme_id):
        registered = re.findall(r"registerTheme\('([a-z]+)'", theme_effects(theme_id))
        assert registered == [theme_id]

    def test_fonts_swap_in_over_the_fallback(self, theme_id):
        faces = re.findall(r"@font-face\s*\{[^}]*\}", theme_styles(theme_id))
        assert [face for face in faces if "font-display: swap" not in face] == []

    def test_deferred_files_fit_the_budget(self, theme_id):
        size = sum(
            (SITE_FILES / path).stat().st_size for path in deferred_files(theme_id)
        )
        assert size <= DEFERRED_ASSETS_BUDGET


class TestThemeContrast:
    @pytest.mark.parametrize(("theme_id", "text", "surface"), CONTRAST_PAIRS)
    def test_text_meets_aa_on_every_surface_it_may_sit_on(
        self, theme_id, text, surface
    ):
        tokens = theme_tokens(theme_styles(theme_id), theme_id)
        assert contrast(tokens[text], tokens[surface]) >= AA_NORMAL_TEXT

    @pytest.mark.parametrize("theme_id", THEME_IDS)
    def test_every_theme_declares_text_on_ground_and_surface(self, theme_id):
        declared = [pair for pair in CONTRAST_PAIRS if pair[0] == theme_id]
        expected = [(theme_id, "ink", "ground"), (theme_id, "ink", "surface")]
        assert not_among(expected, declared) == []


# --- Files of the site ---


class TestSiteFiles:
    @pytest.mark.parametrize("address", SCRIPT_ASSETS.values())
    def test_script_address_is_versioned_and_served_by_the_site(self, address):
        assert re.fullmatch(r"assets/vendor/[a-z]+-\d+\.\d+\.\d+/[\w.]+\.js", address)
        assert (SITE_FILES / address).is_file()

    @pytest.mark.parametrize(("theme_id", "address"), THEME_FILES)
    def test_theme_file_is_served_by_the_site(self, theme_id, address):
        assert (SITE_FILES / address).is_file()

    def test_page_names_no_file_the_site_lacks(self, page):
        named = own_assets(page)
        assert named, "expected the page to name the files it may fetch"
        assert [
            address for address in named if not (SITE_FILES / address).is_file()
        ] == []

    def test_page_fetches_no_script_until_a_theme_asks(self, page):
        assert [e for e in elements(page, "script") if "src" in e.attributes] == []

    @pytest.mark.parametrize(
        "directory",
        sorted(path.parent for path in SITE_FILES.glob("assets/*/*/LICENSE*")),
        ids=lambda path: path.name,
    )
    def test_vendored_directory_is_listed_in_the_assets_record(self, directory):
        record = (SITE_FILES / "assets/README.md").read_text()
        assert f"{directory.parent.name}/{directory.name}/" in record

    def test_every_vendored_directory_carries_its_licence(self):
        vendored = [path for path in SITE_FILES.glob("assets/*/*") if path.is_dir()]
        unlicensed = [path.name for path in vendored if not list(path.glob("LICENSE*"))]
        assert vendored and unlicensed == []


def site_headers(source: str) -> list[dict]:
    """The headers the static site sends for files matching *source*."""
    settings = tomllib.loads(SITE_SETTINGS.read_text())
    return [
        rule["headers"]
        for rule in settings["advanced"]["headers"]
        if rule["source"] == source
    ]


def publish_step(name: str) -> str:
    """The script of one step of the publish workflow."""
    workflow = yaml.safe_load(PUBLISH_WORKFLOW.read_text())
    (script,) = [
        step["run"]
        for step in workflow["jobs"]["publish"]["steps"]
        if step.get("name") == name
    ]
    return script


class TestStaticSite:
    def test_html_is_revalidated_on_each_visit(self):
        assert site_headers("**/*.html") == [{"Cache-Control": "no-cache"}]

    def test_versioned_assets_are_kept_without_asking_again(self):
        (headers,) = site_headers("**/assets/**")
        (lifetime,) = re.findall(r"max-age=(\d+)", headers["Cache-Control"])
        assert "immutable" in headers["Cache-Control"]
        assert int(lifetime) >= ONE_YEAR_IN_SECONDS

    def test_publish_stages_the_site_files_beside_the_page(self):
        staged = publish_step("Stage the static site")
        assert (
            "cp -R cv-forge/deploy/site/static/. cv-forge/deploy/site/public/" in staged
        )
        assert "cv-forge/deploy/site/public/index.html" in staged

    def test_publish_fails_when_an_asset_the_page_names_does_not_answer(self):
        check = publish_step("Verify the published site is live")
        asked = check.split("asset=", 1)[1]
        assert "assets/" in asked and "${url}${asset}" in asked
        assert asked.count("exit 1") == 2


@pytest.mark.integration
class TestPageBudget:
    def test_real_page_fits_the_raw_budget(self, real_store):
        assert len(render_html(real_store).encode()) <= PAGE_BUDGET

    def test_real_page_fits_the_compressed_budget(self, real_store):
        compressed = gzip.compress(render_html(real_store).encode(), compresslevel=9)
        assert len(compressed) <= COMPRESSED_PAGE_BUDGET


# --- Styles and script: the same for any data ---


class TestStylesAndScript:
    @pytest.mark.parametrize(
        "construct",
        [
            pytest.param("scroll-snap", id="scroll snapping"),
            pytest.param("infinite", id="endless animation"),
        ],
    )
    def test_styles_leave_out(self, page, construct):
        assert construct not in stylesheet(page)

    def test_no_rule_limits_the_height_of_what_it_styles(self, page):
        """A panel opens to its full height; a short window may still be asked about."""
        limiting = [
            selector
            for selector, body in screen_rules(stylesheet(page))
            if any(name == "max-height" for name, _ in declarations(body))
        ]
        assert limiting == []

    def test_base_layer_gives_way_to_any_theme_rule(self, page):
        assert stylesheet(page).count("@layer base {") == 1

    def test_keyboard_focus_is_outlined(self, page):
        (focus_style,) = [
            body
            for selector, body in screen_rules(stylesheet(page))
            if selector == ":focus-visible"
        ]
        assert "outline" in {name for name, _ in declarations(focus_style)}

    def test_motion_yields_to_the_reduced_motion_preference(self, page):
        assert "@media (prefers-reduced-motion: reduce)" in stylesheet(page)

    def test_address_can_ask_for_motion_where_the_system_asks_for_less(self, page):
        stilled = [
            selector
            for selector, body in screen_rules(stylesheet(page))
            if "animation: none" in body
        ]
        assert stilled
        assert [s for s in stilled if ':root:not([data-motion="on"])' not in s] == []

    def test_script_asks_before_it_moves_anything(self, page):
        assert "prefers-reduced-motion: reduce" in script(page)

    def test_page_offers_no_font_picker(self, page):
        assert elements(page, "select") == []

    def test_script_does_not_count_numbers_up(self, page):
        assert "requestAnimationFrame" not in script(page)


class TestPrint:
    def test_print_names_the_typeset_pdf(self, page):
        assert "https://example.com/cv.pdf" in text_inside(page, ".print-only")

    def test_print_keeps_sections_and_panel_labels(self, page):
        hidden = selectors_hidden(print_rules(stylesheet(page)))
        dropped = [s for s in hidden if re.search(r"section|details|summary", s)]
        assert dropped == []

    def test_print_leaves_out_what_a_theme_drew(self, page):
        hidden = [
            selector
            for prelude in selectors_hidden(print_rules(stylesheet(page)))
            for selector in selectors(prelude)
        ]
        assert not_among(["svg", "canvas"], hidden) == []

    def test_print_is_ink_on_white(self, page):
        (palette,) = [
            body
            for selector, body in print_rules(stylesheet(page))
            if selector == ":root"
        ]
        tokens = dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9a-f]{6})", palette))
        assert (tokens["ground"], tokens["surface"], tokens["ink"]) == (
            "#ffffff",
            "#ffffff",
            "#000000",
        )
        assert not_among(list(BASE_TOKENS), list(tokens)) == []

    def test_no_theme_reaches_paper(self, page):
        printed = [selector for selector, _ in print_rules(stylesheet(page))]
        assert [selector for selector in printed if "data-theme" in selector] == []

    def test_themes_are_confined_to_the_screen(self, page):
        themed = [
            selector
            for selector, _ in screen_rules(stylesheet(page))
            if "data-theme" in selector
        ]
        outside = stylesheet(page).split("@media screen {")[0]
        assert themed and "data-theme" not in outside
