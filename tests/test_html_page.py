"""Tests for the public HTML page.

The page must read cleanly, carry every outcome the data holds, and depend on
neither script, browser storage nor another origin to be read.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import EntryId, Project
from cv_forge.render.renderers import (
    _html_period_filter,
    _panel_label_filter,
    _sentences_filter,
    render_html,
)
from tests.support.html_page import (
    Page,
    absent,
    contrast,
    declarations,
    default_palette,
    doubled_full_stops,
    elements,
    entity_lookalikes,
    first_children,
    head_metadata,
    headings_inside,
    icon_text,
    labelled_panels,
    labels_miscounting,
    loads_beyond_the_page,
    meta_content,
    not_appearing_once,
    outline,
    parse_page,
    present,
    print_rules,
    publications_listed,
    read_part,
    screen_rules,
    script,
    script_blocks,
    selectors_hidden,
    structured_data,
    stylesheet,
    text_inside,
    text_outside,
    texts_of,
    visible_text,
)
from tests.support.html_page_data import (
    HOSTILE_MARKUP,
    THESIS,
    page_holding,
    with_outcomes,
    with_thesis_supervision,
    work_projects,
)
from tests.support.typeset import (
    fields_not_printed_as_written,
    fields_on_the_page,
    with_publications_of_any_year,
)

EN_DASH = "\u2013"

DESCRIBED_PROJECT = Project(
    id=EntryId("proj-described"),
    name="Described",
    goal="Rank widgets.",
    description="Learns to rank.",
    keywords=["ranking"],
)
BARE_PROJECT = Project(id=EntryId("proj-bare"), name="Bare")

# --- Text filters ---


class TestPeriodFilter:
    @pytest.mark.parametrize(
        ("start", "end", "expected"),
        [
            ("2021", "2023", f"2021{EN_DASH}2023"),
            ("2022-06", "2022-12", f"Jun{EN_DASH}Dec 2022"),
            ("2021-11", "2022-02", f"Nov 2021{EN_DASH}Feb 2022"),
            ("2022-06", "2023", f"Jun 2022{EN_DASH}2023"),
            ("1999", "1999", "1999"),
            ("2022-06", "2022-06", "Jun 2022"),
            ("2025", "", f"2025{EN_DASH}Present"),
            ("2025-03", "", f"Mar 2025{EN_DASH}Present"),
            ("", "", ""),
        ],
    )
    def test_formats_a_date_range_for_readers(self, start, end, expected):
        entry = SimpleNamespace(start_date=start, end_date=end)
        assert _html_period_filter(entry) == expected


class TestSentencesFilter:
    @pytest.mark.parametrize(
        ("fragments", "expected"),
        [
            (["Led a team.", "Built a pipeline."], "Led a team. Built a pipeline."),
            (["Led a team", "Built a pipeline"], "Led a team. Built a pipeline."),
            (["Shipped it!", "Did it work?"], "Shipped it! Did it work?"),
            (["  Padded.  "], "Padded."),
            ([], ""),
        ],
    )
    def test_ends_each_fragment_with_one_full_stop(self, fragments, expected):
        assert _sentences_filter(fragments) == expected


class TestPanelLabelFilter:
    @pytest.mark.parametrize(
        ("projects", "outcomes_inside", "expected"),
        [
            pytest.param(
                [DESCRIBED_PROJECT, BARE_PROJECT],
                0,
                "2 projects: goals, methods, stack",
                id="no outcome inside",
            ),
            pytest.param(
                [DESCRIBED_PROJECT, BARE_PROJECT],
                1,
                "2 projects: 1 more outcome, goals, methods, stack",
                id="one outcome inside",
            ),
            pytest.param(
                [DESCRIBED_PROJECT, BARE_PROJECT],
                4,
                "2 projects: 4 more outcomes, goals, methods, stack",
                id="several outcomes inside",
            ),
            pytest.param(
                [BARE_PROJECT], 2, "1 project: 2 more outcomes", id="outcomes only"
            ),
            pytest.param([BARE_PROJECT], 0, "1 project", id="names only"),
        ],
    )
    def test_says_how_much_the_panel_holds_and_of_what(
        self, projects, outcomes_inside, expected
    ):
        assert _panel_label_filter(projects, outcomes_inside) == expected


# --- The page, whatever the data ---

PAGE_VARIANTS = ("enriched", "plain")

# Selectors that may stay unseen on screen, because they hold no content.
UNSEEN_ON_SCREEN_BY_DESIGN = frozenset(
    {
        # The browser's own marker; the page draws its own.
        "summary::-webkit-details-marker",
        # A note addressed to the reader of a printout.
        ".print-only",
    }
)


class PageContract:
    """What every render of the page must satisfy; a subclass supplies ``store``."""

    @pytest.fixture(params=PAGE_VARIANTS)
    def page(self, request, store) -> Page:
        return parse_page(render_html(store, enrich=request.param == "enriched"))

    def test_markup_nests_cleanly(self, page):
        assert page.misnested == ()

    def test_visible_text_shows_no_html_entities(self, page):
        assert entity_lookalikes(visible_text(page)) == []

    def test_no_sentence_ends_in_doubled_full_stops(self, page):
        assert doubled_full_stops(visible_text(page)) == []

    def test_every_project_achievement_appears_exactly_once(self, page, store):
        achievements = [a for p in work_projects(store) for a in p.achievements]
        assert not_appearing_once(achievements, visible_text(page)) == []

    def test_every_project_goal_is_on_the_page(self, page, store):
        goals = [p.goal for p in work_projects(store) if p.goal]
        assert absent(goals, visible_text(page)) == []

    def test_every_team_and_project_is_named(self, page, store):
        teams = [w.department for w in store.resume.work if w.department]
        projects = [p.name for p in work_projects(store)]
        assert absent(teams + projects, visible_text(page)) == []

    def test_every_panel_label_counts_the_outcomes_inside(self, page, store):
        outcomes = [a for p in work_projects(store) for a in p.achievements]
        assert labels_miscounting(outcomes, labelled_panels(page)) == []

    def test_every_publication_is_listed_outside_the_panels(self, page, store):
        papers = [p.name for p in store.resume.publications]
        assert absent(papers, text_outside(page, "details")) == []

    def test_page_loads_nothing_but_itself(self, page):
        assert loads_beyond_the_page(page) == []

    def test_no_style_rule_hides_content_on_screen(self, page):
        hidden = selectors_hidden(screen_rules(stylesheet(page)))
        assert set(hidden) <= UNSEEN_ON_SCREEN_BY_DESIGN

    def test_only_the_script_built_navigation_waits_for_script(self, page):
        assert [e.tag for e in page.elements if "hidden" in e.attributes] == ["nav"]

    def test_every_panel_is_a_native_disclosure_led_by_its_summary(self, page):
        leading = first_children(page, "details")
        assert leading, "expected the page to hold at least one panel"
        assert set(leading) == {"summary"}

    def test_headings_stay_outside_panel_summaries(self, page):
        # Some screen readers drop the heading role of a summary's children.
        assert headings_inside(page, "summary") == []

    def test_contact_details_stay_out_of_the_head_metadata(self, page, store):
        info = store.resume.personal_info
        private = [info.email, info.phone, info.location.postal_code]
        assert present([p for p in private if p], head_metadata(page)) == []

    def test_email_address_and_phone_number_stay_off_the_page(self, store):
        info = store.resume.personal_info
        private = [detail for detail in (info.email, info.phone) if detail]
        assert present(private, render_html(store)) == []

    def test_structured_data_links_only_to_profiles_the_page_shows(self, page):
        shown = {link.attributes.get("href") for link in elements(page, "a")}
        linked = structured_data(page)["mainEntity"].get("sameAs", [])
        assert set(linked) <= shown


class TestPageContractOnFixtureData(PageContract):
    @pytest.fixture
    def store(self, minimal_store) -> ResumeStore:
        return minimal_store


class TestPageContractOnShowcaseData(PageContract):
    """Fills the outcomes, goals, teams and thesis the minimal fixture lacks."""

    @pytest.fixture
    def store(self, showcase_store) -> ResumeStore:
        return showcase_store


@pytest.mark.integration
class TestPageContractOnRealData(PageContract):
    @pytest.fixture
    def store(self, real_store) -> ResumeStore:
        return real_store


# --- Contact details ---


class TestContactDetails:
    def test_ask_me_stands_in_for_the_email_address_and_phone_number(self, page):
        assert "Ask me" in text_inside(page, "section")


# --- Roles, their outcomes and their panels ---


class TestRoleEntries:
    def test_role_names_its_team_beside_the_title(self, page):
        assert "Senior Engineer, Search Quality" in text_outside(page, "details")

    def test_month_dates_read_as_month_names(self, page):
        assert f"Jun{EN_DASH}Dec 2022" in visible_text(page)

    def test_role_tags_are_joined_by_a_real_middle_dot(self, page):
        assert "Tech Lead \u00b7 ML Engineer" in visible_text(page)

    def test_each_project_leads_with_an_outcome_outside_its_panel(self, page):
        leading = [
            "Cut build time by 40%.",
            "Raised precision & recall by 5%.",
            "Adopted by 12 teams.",
        ]
        assert absent(leading, text_outside(page, "details")) == []

    def test_outcomes_beyond_the_third_wait_in_their_project_panel(self, page):
        waiting = ["Won the tooling award.", "Retired two legacy models."]
        assert absent(waiting, text_inside(page, "details")) == []

    def test_goals_and_methods_are_one_action_away(self, page):
        depth = [
            "Goal: Cut the build time of widgets.",
            "Approach: Compiles widgets ahead of time.",
            "Goal: Rank widgets by relevance.",
        ]
        assert absent(depth, text_inside(page, "details")) == []

    def test_summary_stands_in_only_for_a_role_without_outcomes(self, page):
        text = visible_text(page)
        assert "Kept the build farm running." in text
        assert "Tech lead for ranking." not in text

    @pytest.mark.parametrize(
        "label",
        [
            "2 projects: 2 more outcomes, goals, methods, stack",
            "1 project: methods",
            "1 project: goals, methods",
        ],
    )
    def test_panel_label_says_what_it_holds_and_how_much(self, page, label):
        assert label in texts_of(page, "summary")

    def test_degree_names_the_thesis_written_for_it(self, page):
        assert THESIS in text_inside(page, ".edu-card")

    def test_thesis_stays_on_the_page_without_the_overlay(self, showcase_store):
        page = parse_page(render_html(showcase_store, enrich=False))
        assert THESIS in text_inside(page, "details")
        assert THESIS not in text_inside(page, ".edu-card")


# --- Publications ---


class TestPublicationList:
    @pytest.fixture
    def page(self, minimal_resume, minimal_semantics) -> Page:
        """Papers of any year, one of them undated, beside one academic position."""
        store = ResumeStore(
            with_publications_of_any_year(minimal_resume), minimal_semantics
        )
        return parse_page(render_html(store))

    def test_lists_every_publication_newest_first_whatever_its_year(self, page):
        assert publications_listed(page) == [
            "Widgets at Scale",
            "Deep NLP for Widgets",
            "Widgets Without a Date",
        ]

    def test_lists_publications_when_no_position_is_academic(
        self, minimal_resume, minimal_semantics
    ):
        industry_only = minimal_resume.model_copy(
            update={"work": minimal_resume.work[:1]}
        )
        page = parse_page(render_html(ResumeStore(industry_only, minimal_semantics)))
        assert publications_listed(page) == ["Deep NLP for Widgets"]

    def test_undated_publication_shows_its_venue_alone(self, page):
        assert "Widget Workshop" in texts_of(page, ".achievement-meta")


# --- Head metadata ---


class TestHeadMetadata:
    def test_description_introduces_the_person_in_their_own_words(self, page):
        assert meta_content(page, "description") == (
            "Test Candidate, Senior Engineer. I build widgets."
        )

    def test_structured_data_describes_the_person(self, page):
        profile = structured_data(page)
        person = profile["mainEntity"]
        assert (profile["@type"], person["@type"]) == ("ProfilePage", "Person")
        assert (person["name"], person["jobTitle"]) == (
            "Test Candidate",
            "Senior Engineer",
        )

    def test_structured_data_lists_profiles_schools_languages_and_skills(self, page):
        person = structured_data(page)["mainEntity"]
        assert person["sameAs"] == [
            "https://github.com/test",
            "https://linkedin.com/in/test",
        ]
        assert [school["name"] for school in person["alumniOf"]] == ["Test University"]
        assert person["knowsLanguage"] == ["English"]
        assert person["knowsAbout"] == ["Python", "Java", "PyTorch", "TensorFlow"]

    def test_personal_website_the_page_does_not_show_stays_private(self, page):
        assert "https://example.com/" not in head_metadata(page)

    def test_icon_travels_inside_the_page(self, page):
        (icon,) = elements(page, "link", rel="icon")
        assert icon.attributes["href"].startswith("data:image/svg+xml,")

    @pytest.mark.parametrize(
        ("tag", "expected"),
        [
            ("2026.09.14", "2026-09-14"),
            ("2026.09.14.2", "2026-09-14"),
            ("v1.4.0", None),
            ("2026.13.40", None),
            (None, None),
        ],
    )
    def test_calendar_release_tag_dates_the_page(self, minimal_store, tag, expected):
        page = parse_page(render_html(minimal_store, release_tag=tag))
        assert structured_data(page).get("dateModified") == expected


# --- Free text, printed as written ---


# For each way the page hands a value on, fields from across the page that
# must be found there: the checks only cover the fields they can find.
FIELDS_READ_BACK = {
    "text": {
        "personal_info.name",
        "personal_info.summary",
        "work[0].roles[1]",
        "work[0].highlights[0]",
        "work[0].projects[0].achievements[0]",
        "work[0].projects[0].achievements[2]",
        "work[0].projects[1].goal",
        "work[0].projects[0].keywords[0]",
        "work[1].summary",
        "work[2].projects[0].name",
        "publications[0].name",
        "patents[0].title",
        "skills[0].skills[1].keywords[0]",
        "education[0].study_type",
        "leadership[0].items[0].description",
        "languages[0].fluency",
        "book_reviews[0].author",
        "projects[0].url",
        "conferences[0].name",
        "memberships[1].organization",
        "interests[0].keywords[0]",
    },
    "tab title": {"personal_info.name"},
    "attribute values": {
        "personal_info.name",
        "personal_info.label",
        "personal_info.summary",
        "personal_info.profiles[0].url",
        "personal_info.profiles[2].url",
        "projects[0].url",
    },
    "structured data": {
        "personal_info.name",
        "personal_info.label",
        "personal_info.summary",
        "personal_info.profiles[1].url",
        "institutions[1].name",
        "skills[0].skills[0].keywords[1]",
        "languages[0].language",
    },
}


class TestHostileText:
    """Whatever a value holds, the browser takes it for text and never for markup.

    Every free-text field holds the hostile text at once. The release tag
    takes it too: the one value that reaches the page from outside the data.
    """

    @pytest.fixture(params=PAGE_VARIANTS)
    def pages(
        self, request, minimal_resume, minimal_semantics
    ) -> tuple[Page, Page, dict[str, str]]:
        """The hostile page, the same page holding plain text, each field's value."""
        variant = {"enrich": request.param == "enriched"}
        hostile, values = page_holding(
            HOSTILE_MARKUP, minimal_resume, minimal_semantics, **variant
        )
        plain, _ = page_holding("", minimal_resume, minimal_semantics, **variant)
        return hostile, plain, values

    @pytest.mark.parametrize("part", FIELDS_READ_BACK)
    def test_every_field_reads_as_written(self, part, pages):
        hostile, plain, values = pages
        misread = fields_not_printed_as_written(
            read_part(hostile, part), read_part(plain, part), values
        )
        assert misread == []

    @pytest.mark.parametrize("part", FIELDS_READ_BACK)
    def test_fields_from_across_the_page_can_be_read_back(self, part, pages):
        _, plain, values = pages
        found = fields_on_the_page(read_part(plain, part), values)
        assert FIELDS_READ_BACK[part] <= set(found)

    def test_hostile_text_adds_no_element_or_attribute(self, pages):
        hostile, plain, _ = pages
        assert hostile.misnested == ()
        assert outline(hostile) == outline(plain)

    def test_structured_data_block_holds_no_character_that_could_end_it(self, pages):
        # A browser ends the block at "</script" wherever it stands, inside a
        # JSON string too, and "<!--" changes where it looks for that end.
        hostile, _, _ = pages
        (block,) = script_blocks(hostile, json_ld=True)
        assert "<" not in block

    def test_release_tag_reads_as_written_in_the_head_and_the_footer(
        self, minimal_store
    ):
        page = parse_page(render_html(minimal_store, release_tag=HOSTILE_MARKUP))
        assert meta_content(page, "cv-release-tag") == HOSTILE_MARKUP
        assert f"Release {HOSTILE_MARKUP}" in text_inside(page, "footer")

    @pytest.mark.parametrize(
        ("name", "initials"),
        [
            pytest.param("<Ana> &Co", "<&", id="markup"),
            pytest.param("\"Ana\" 'Co'", "\"'", id="quotes"),
            pytest.param("#Ana %Co", "#%", id="url syntax"),
        ],
    )
    def test_icon_draws_the_initials_as_written(
        self, name, initials, minimal_resume, minimal_semantics
    ):
        personal_info = minimal_resume.personal_info.model_copy(update={"name": name})
        named = minimal_resume.model_copy(update={"personal_info": personal_info})
        page = parse_page(render_html(ResumeStore(named, minimal_semantics)))
        assert icon_text(page) == initials


# --- Styles and script: the same for any data ---


AA_NORMAL_TEXT = 4.5

# Custom properties of the default theme: what text is drawn in, and on what.
TEXT_COLORS = ("ink", "ink-muted", "accent")
SURFACES = ("bg", "bg-card", "accent-bg")


class TestStylesAndScript:
    @pytest.mark.parametrize("surface", SURFACES)
    @pytest.mark.parametrize("text", TEXT_COLORS)
    def test_default_theme_text_meets_aa_contrast(self, page, text, surface):
        palette = default_palette(stylesheet(page))
        assert contrast(palette[text], palette[surface]) >= AA_NORMAL_TEXT

    @pytest.mark.parametrize(
        "construct",
        [
            pytest.param("scroll-snap", id="scroll snapping"),
            pytest.param("infinite", id="endless animation"),
            pytest.param("max-height", id="height limit on open panels"),
        ],
    )
    def test_styles_leave_out(self, page, construct):
        assert construct not in stylesheet(page)

    def test_keyboard_focus_is_outlined(self, page):
        (focus_style,) = [
            body
            for selector, body in screen_rules(stylesheet(page))
            if selector == ":focus-visible"
        ]
        assert "outline" in {name for name, _ in declarations(focus_style)}

    def test_motion_yields_to_the_reduced_motion_preference(self, page):
        assert "prefers-reduced-motion" in stylesheet(page)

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

    def test_print_overrides_the_theme_the_picker_set(self, page):
        (palette,) = [
            body
            for selector, body in print_rules(stylesheet(page))
            if selector == ":root"
        ]
        overridden = re.findall(r"(--[\w-]+)\s*:[^;]*!important", palette)
        assert {"--bg", "--bg-card", "--ink", "--ink-muted", "--accent"} <= set(
            overridden
        )


# --- Static site ---

SITE_SETTINGS = Path(__file__).parents[1] / "deploy/site/settings/config.toml"


class TestStaticSite:
    def test_html_is_revalidated_on_each_visit(self):
        settings = tomllib.loads(SITE_SETTINGS.read_text())
        html_headers = [
            rule["headers"]
            for rule in settings["advanced"]["headers"]
            if rule["source"] == "**/*.html"
        ]
        assert html_headers == [{"Cache-Control": "no-cache"}]


# --- Fixtures ---


@pytest.fixture
def page(showcase_store) -> Page:
    """The showcase data rendered, for every class that does not supply its own."""
    return parse_page(render_html(showcase_store))


@pytest.fixture
def showcase_store(minimal_resume, minimal_semantics) -> ResumeStore:
    return ResumeStore(
        with_outcomes(minimal_resume), with_thesis_supervision(minimal_semantics)
    )
