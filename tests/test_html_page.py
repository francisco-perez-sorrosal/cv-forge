"""Tests for the public HTML page.

The page must read cleanly, carry every outcome the data holds, and depend on
neither script, browser storage nor another origin to be read.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote
from xml.etree import ElementTree

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import (
    EntryId,
    Location,
    Profile,
    Project,
    Resume,
    WorkEntry,
)
from cv_forge.models.semantics import (
    Relationship,
    RelationshipType,
    SemanticOverlay,
)
from cv_forge.render.renderers import (
    _html_period_filter,
    _panel_label_filter,
    _sentences_filter,
    render_html,
)
from tests.support.typeset import (
    fields_not_printed_as_written,
    fields_on_the_page,
    fully_populated,
    with_publications_of_any_year,
    with_text_in_every_field,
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


class PageContract:
    """What every render of the page must satisfy; a subclass supplies ``store``."""

    @pytest.fixture(params=PAGE_VARIANTS)
    def page(self, request, store) -> Page:
        return _parse(render_html(store, enrich=request.param == "enriched"))

    def test_markup_nests_cleanly(self, page):
        assert page.misnested == ()

    def test_visible_text_shows_no_html_entities(self, page):
        assert _entity_lookalikes(_visible_text(page)) == []

    def test_no_sentence_ends_in_doubled_full_stops(self, page):
        assert _doubled_full_stops(_visible_text(page)) == []

    def test_every_project_achievement_appears_exactly_once(self, page, store):
        achievements = [a for p in _work_projects(store) for a in p.achievements]
        assert _not_appearing_once(achievements, _visible_text(page)) == []

    def test_every_project_goal_is_on_the_page(self, page, store):
        goals = [p.goal for p in _work_projects(store) if p.goal]
        assert _absent(goals, _visible_text(page)) == []

    def test_every_team_and_project_is_named(self, page, store):
        teams = [w.department for w in store.resume.work if w.department]
        projects = [p.name for p in _work_projects(store)]
        assert _absent(teams + projects, _visible_text(page)) == []

    def test_every_panel_label_counts_the_outcomes_inside(self, page, store):
        outcomes = [a for p in _work_projects(store) for a in p.achievements]
        assert _labels_miscounting(outcomes, _panels(page)) == []

    def test_every_publication_is_listed_outside_the_panels(self, page, store):
        papers = [p.name for p in store.resume.publications]
        assert _absent(papers, _text_outside(page, "details")) == []

    def test_page_loads_nothing_but_itself(self, page):
        assert _loads_beyond_the_page(page) == []

    def test_no_style_rule_hides_content_on_screen(self, page):
        hidden = _selectors_hidden(_screen_rules(_styles(page)))
        assert set(hidden) <= UNSEEN_ON_SCREEN_BY_DESIGN

    def test_only_the_script_built_navigation_waits_for_script(self, page):
        assert [e.tag for e in page.elements if "hidden" in e.attributes] == ["nav"]

    def test_every_panel_is_a_native_disclosure_led_by_its_summary(self, page):
        leading = _first_children(page, "details")
        assert leading, "expected the page to hold at least one panel"
        assert set(leading) == {"summary"}

    def test_headings_stay_outside_panel_summaries(self, page):
        # Some screen readers drop the heading role of a summary's children.
        assert _headings_inside(page, "summary") == []

    def test_contact_details_stay_out_of_the_head_metadata(self, page, store):
        info = store.resume.personal_info
        private = [info.email, info.phone, info.location.postal_code]
        assert _present([p for p in private if p], _head_metadata(page)) == []

    def test_structured_data_links_only_to_profiles_the_page_shows(self, page):
        shown = {link.attributes.get("href") for link in _elements(page, "a")}
        linked = _structured_data(page)["mainEntity"].get("sameAs", [])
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


# --- Roles, their outcomes and their panels ---

THESIS = "PhD Thesis: Parsing Widgets at Scale"


class TestRoleEntries:
    def test_role_names_its_team_beside_the_title(self, page):
        assert "Senior Engineer, Search Quality" in _text_outside(page, "details")

    def test_month_dates_read_as_month_names(self, page):
        assert f"Jun{EN_DASH}Dec 2022" in _visible_text(page)

    def test_role_tags_are_joined_by_a_real_middle_dot(self, page):
        assert "Tech Lead \u00b7 ML Engineer" in _visible_text(page)

    def test_each_project_leads_with_an_outcome_outside_its_panel(self, page):
        leading = [
            "Cut build time by 40%.",
            "Raised precision & recall by 5%.",
            "Adopted by 12 teams.",
        ]
        assert _absent(leading, _text_outside(page, "details")) == []

    def test_outcomes_beyond_the_third_wait_in_their_project_panel(self, page):
        waiting = ["Won the tooling award.", "Retired two legacy models."]
        assert _absent(waiting, _text_inside(page, "details")) == []

    def test_goals_and_methods_are_one_action_away(self, page):
        depth = [
            "Goal: Cut the build time of widgets.",
            "Approach: Compiles widgets ahead of time.",
            "Goal: Rank widgets by relevance.",
        ]
        assert _absent(depth, _text_inside(page, "details")) == []

    def test_summary_stands_in_only_for_a_role_without_outcomes(self, page):
        text = _visible_text(page)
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
        assert label in _texts_of(page, "summary")

    def test_degree_names_the_thesis_written_for_it(self, page):
        assert THESIS in _text_inside(page, ".edu-card")

    def test_thesis_stays_on_the_page_without_the_overlay(self, showcase_store):
        page = _parse(render_html(showcase_store, enrich=False))
        assert THESIS in _text_inside(page, "details")
        assert THESIS not in _text_inside(page, ".edu-card")


# --- Publications ---


class TestPublicationList:
    @pytest.fixture
    def page(self, minimal_resume, minimal_semantics) -> Page:
        """Papers of any year, one of them undated, beside one academic position."""
        store = ResumeStore(
            with_publications_of_any_year(minimal_resume), minimal_semantics
        )
        return _parse(render_html(store))

    def test_lists_every_publication_newest_first_whatever_its_year(self, page):
        assert _publications_listed(page) == [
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
        page = _parse(render_html(ResumeStore(industry_only, minimal_semantics)))
        assert _publications_listed(page) == ["Deep NLP for Widgets"]

    def test_undated_publication_shows_its_venue_alone(self, page):
        assert "Widget Workshop" in _texts_of(page, ".achievement-meta")


def _publications_listed(page: Page) -> list[str]:
    """Titles in the list headed 'Publications', in reading order."""
    titles = [t for t in page.texts if _matches(t.ancestors[-1], ".achievement-title")]
    return [
        _squash(t.content) for t in titles if _heading_before(page, t) == "Publications"
    ]


def _heading_before(page: Page, text: Text) -> str:
    """The last heading the page shows before *text*."""
    headings = [
        t
        for t in page.texts[: page.texts.index(text)]
        if t.ancestors[-1].tag in HEADINGS
    ]
    return _squash(headings[-1].content) if headings else ""


# --- Head metadata ---


class TestHeadMetadata:
    def test_description_introduces_the_person_in_their_own_words(self, page):
        assert _meta(page, "description") == (
            "Test Candidate, Senior Engineer. I build widgets."
        )

    def test_structured_data_describes_the_person(self, page):
        profile = _structured_data(page)
        person = profile["mainEntity"]
        assert (profile["@type"], person["@type"]) == ("ProfilePage", "Person")
        assert (person["name"], person["jobTitle"]) == (
            "Test Candidate",
            "Senior Engineer",
        )

    def test_structured_data_lists_profiles_schools_languages_and_skills(self, page):
        person = _structured_data(page)["mainEntity"]
        assert person["sameAs"] == [
            "https://github.com/test",
            "https://linkedin.com/in/test",
        ]
        assert [school["name"] for school in person["alumniOf"]] == ["Test University"]
        assert person["knowsLanguage"] == ["English"]
        assert person["knowsAbout"] == ["Python", "Java", "PyTorch", "TensorFlow"]

    def test_personal_website_the_page_does_not_show_stays_private(self, page):
        assert "https://example.com/" not in _head_metadata(page)

    def test_icon_travels_inside_the_page(self, page):
        (icon,) = _elements(page, "link", rel="icon")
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
        page = _parse(render_html(minimal_store, release_tag=tag))
        assert _structured_data(page).get("dateModified") == expected


# --- Free text, printed as written ---

# Markup, quotes, ampersands, entities, template syntax and the tags that end
# a script, a style or a title. Single spaces, so a value survives collapsed
# whitespace, and no sentence end, so the page description quotes the summary
# whole.
HOSTILE_MARKUP = (
    """<b>bold</b> <img src=x onerror=alert(1)> "double" 'single' `tick` R&D """
    """&amp; &#60; &lt </script><script>alert(1)</script> </style> </title> """
    """<!-- --> ]]> {{ name }} C:\\dir"""
)

# For each way the page hands a value on, fields from across the page that
# must be found there: the checks only cover the fields they can find.
FIELDS_READ_BACK = {
    "text": {
        "personal_info.name",
        "personal_info.summary",
        "personal_info.phone",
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
        hostile, values = _page_holding(
            HOSTILE_MARKUP, minimal_resume, minimal_semantics, **variant
        )
        plain, _ = _page_holding("", minimal_resume, minimal_semantics, **variant)
        return hostile, plain, values

    @pytest.mark.parametrize("part", FIELDS_READ_BACK)
    def test_every_field_reads_as_written(self, part, pages):
        hostile, plain, values = pages
        misread = fields_not_printed_as_written(
            _read(hostile, part), _read(plain, part), values
        )
        assert misread == []

    @pytest.mark.parametrize("part", FIELDS_READ_BACK)
    def test_fields_from_across_the_page_can_be_read_back(self, part, pages):
        _, plain, values = pages
        found = fields_on_the_page(_read(plain, part), values)
        assert FIELDS_READ_BACK[part] <= set(found)

    def test_hostile_text_adds_no_element_or_attribute(self, pages):
        hostile, plain, _ = pages
        assert hostile.misnested == ()
        assert _outline(hostile) == _outline(plain)

    def test_structured_data_block_holds_no_character_that_could_end_it(self, pages):
        # A browser ends the block at "</script" wherever it stands, inside a
        # JSON string too, and "<!--" changes where it looks for that end.
        hostile, _, _ = pages
        (block,) = _script_blocks(hostile, json_ld=True)
        assert "<" not in block

    def test_release_tag_reads_as_written_in_the_head_and_the_footer(
        self, minimal_store
    ):
        page = _parse(render_html(minimal_store, release_tag=HOSTILE_MARKUP))
        assert _meta(page, "cv-release-tag") == HOSTILE_MARKUP
        assert f"Release {HOSTILE_MARKUP}" in _text_inside(page, "footer")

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
        page = _parse(render_html(ResumeStore(named, minimal_semantics)))
        assert _icon_text(page) == initials


def _page_holding(
    text: str, resume: Resume, semantics: SemanticOverlay, *, enrich: bool
) -> tuple[Page, dict[str, str]]:
    """The page of a resume whose free-text fields all hold a numbered *text*.

    Returns the page and the value each field received.
    """
    filled, _, values = with_text_in_every_field(_with_every_section(resume), text)
    store = ResumeStore(filled, _with_thesis_supervision(semantics))
    return _parse(render_html(store, enrich=enrich)), values


def _with_every_section(resume: Resume) -> Resume:
    """The showcase resume plus the sections and keywords it leaves empty."""
    populated = fully_populated(_with_outcomes(resume))
    interests = [
        interest.model_copy(update={"keywords": ["bouldering"]})
        for interest in populated.interests
    ]
    return populated.model_copy(update={"interests": interests})


def _read(page: Page, part: str) -> str:
    """What a browser hands on from one *part* of the page."""
    return PAGE_PARTS[part](page)


def _tab_title(page: Page) -> str:
    return _text_inside(page, "title")


def _attribute_values(page: Page) -> str:
    return " ".join(value for e in page.elements for value in e.attributes.values())


def _structured_strings(page: Page) -> str:
    return " ".join(_strings_in(_structured_data(page)))


def _strings_in(node: object) -> list[str]:
    """Every string a decoded JSON value holds, at any depth."""
    if isinstance(node, dict):
        return [found for value in node.values() for found in _strings_in(value)]
    if isinstance(node, list):
        return [found for item in node for found in _strings_in(item)]
    return [node] if isinstance(node, str) else []


def _outline(page: Page) -> list[tuple[str, list[str]]]:
    """Every element with the names of its attributes, in document order."""
    return [(e.tag, sorted(e.attributes)) for e in page.elements]


def _icon_text(page: Page) -> str:
    """The text the page's icon draws: a URL-encoded SVG inside a data URI."""
    (icon,) = _elements(page, "link", rel="icon")
    _, _, encoded = icon.attributes["href"].partition(",")
    return "".join(ElementTree.fromstring(unquote(encoded)).itertext())


# --- Styles and script: the same for any data ---


AA_NORMAL_TEXT = 4.5

# Custom properties of the default theme: what text is drawn in, and on what.
TEXT_COLORS = ("ink", "ink-muted", "accent")
SURFACES = ("bg", "bg-card", "accent-bg")


class TestStylesAndScript:
    @pytest.mark.parametrize("surface", SURFACES)
    @pytest.mark.parametrize("text", TEXT_COLORS)
    def test_default_theme_text_meets_aa_contrast(self, page, text, surface):
        palette = _default_palette(_styles(page))
        assert _contrast(palette[text], palette[surface]) >= AA_NORMAL_TEXT

    @pytest.mark.parametrize(
        "construct",
        [
            pytest.param("scroll-snap", id="scroll snapping"),
            pytest.param("infinite", id="endless animation"),
            pytest.param("max-height", id="height limit on open panels"),
        ],
    )
    def test_styles_leave_out(self, page, construct):
        assert construct not in _styles(page)

    def test_keyboard_focus_is_outlined(self, page):
        (focus_style,) = [
            body
            for selector, body in _screen_rules(_styles(page))
            if selector == ":focus-visible"
        ]
        assert "outline" in {name for name, _ in _declarations(focus_style)}

    def test_motion_yields_to_the_reduced_motion_preference(self, page):
        assert "prefers-reduced-motion" in _styles(page)

    def test_page_offers_no_font_picker(self, page):
        assert _elements(page, "select") == []

    def test_script_does_not_count_numbers_up(self, page):
        assert "requestAnimationFrame" not in _script(page)


class TestPrint:
    def test_print_names_the_typeset_pdf(self, page):
        assert "https://example.com/cv.pdf" in _text_inside(page, ".print-only")

    def test_print_keeps_sections_and_panel_labels(self, page):
        hidden = _selectors_hidden(_print_rules(_styles(page)))
        dropped = [s for s in hidden if re.search(r"section|details|summary", s)]
        assert dropped == []

    def test_print_overrides_the_theme_the_picker_set(self, page):
        (palette,) = [
            body
            for selector, body in _print_rules(_styles(page))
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


# --- Fixtures and helpers ---


@pytest.fixture
def page(showcase_store) -> Page:
    """The showcase data rendered, for every class that does not supply its own."""
    return _parse(render_html(showcase_store))


@pytest.fixture
def showcase_store(minimal_resume, minimal_semantics) -> ResumeStore:
    return ResumeStore(
        _with_outcomes(minimal_resume), _with_thesis_supervision(minimal_semantics)
    )


def _with_outcomes(resume: Resume) -> Resume:
    """*resume* plus the outcomes, goals, teams, thesis and contact details it lacks."""
    personal_info = resume.personal_info.model_copy(
        update={
            "summary": "I build widgets. I also parse them.",
            "phone": "+1 555 0100",
            "url": "https://example.com/",
            "location": Location(city="Boston", region="MA", postal_code="02139"),
            "profiles": [
                *resume.personal_info.profiles,
                Profile(network="CV PDF", url="https://example.com/cv.pdf"),
            ],
        }
    )
    ranking = WorkEntry(
        id=EntryId("work-acme-2023"),
        institution_id=EntryId("inst-acme"),
        department="Search Quality",
        position="Senior Engineer",
        start_date="2022-06",
        end_date="2022-12",
        summary="Tech lead for ranking.",
        roles=["Tech Lead", "ML Engineer"],
        highlights=["Led a team of 5.", "Built the ML pipeline."],
        projects=[
            Project(
                id=EntryId("proj-widget"),
                name="Widget Builder",
                goal="Cut the build time of widgets.",
                description="Compiles widgets ahead of time.",
                description_label="Approach",
                highlights=["Launched v1.0."],
                achievements=[
                    "Cut build time by 40%.",
                    "Adopted by 12 teams.",
                    "Won the tooling award.",
                ],
                keywords=["python", "ml"],
            ),
            Project(
                id=EntryId("proj-ranker"),
                name="Ranker",
                goal="Rank widgets by relevance.",
                achievements=[
                    # An ampersand shows whether text is escaped exactly once.
                    "Raised precision & recall by 5%.",
                    "Retired two legacy models.",
                ],
                keywords=["ranking"],
            ),
        ],
    )
    build_farm = WorkEntry(
        id=EntryId("work-acme-2019"),
        institution_id=EntryId("inst-acme"),
        department="Platform",
        position="Engineer",
        start_date="2019",
        end_date="2019",
        summary="Kept the build farm running.",
        projects=[
            Project(
                id=EntryId("proj-farm"),
                name="Build Farm",
                description="Runs every build.",
            ),
        ],
    )
    doctorate = WorkEntry(
        id=EntryId("work-testuni-2020"),
        institution_id=EntryId("inst-testuni"),
        department="School of CS",
        position="Researcher",
        start_date="2018",
        end_date="2020",
        roles=["Researcher"],
        summary="NLP research.",
        projects=[
            Project(
                id=EntryId("proj-thesis"),
                name=THESIS,
                goal="Show that widgets parse in linear time.",
                description="Advisor: Prof. Example.",
            ),
        ],
    )
    return resume.model_copy(
        update={
            "personal_info": personal_info,
            "work": [ranking, build_farm, doctorate],
        }
    )


def _with_thesis_supervision(semantics: SemanticOverlay) -> SemanticOverlay:
    supervision = Relationship(
        source_id=EntryId("proj-thesis"),
        target_id=EntryId("edu-testuni-phd"),
        type=RelationshipType.supervised_by,
        description="Thesis written for the doctorate",
    )
    return semantics.model_copy(
        update={"relationships": [*semantics.relationships, supervision]}
    )


def _work_projects(store: ResumeStore) -> list[Project]:
    return [project for work in store.resume.work for project in work.projects]


# Elements that never take an end tag.
VOID_ELEMENTS = frozenset(
    "area base br col embed hr img input link meta source track wbr".split()
)

HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})


@dataclass(frozen=True)
class Element:
    tag: str
    attributes: dict[str, str]
    ancestors: tuple[Element, ...]


@dataclass(frozen=True)
class Text:
    content: str
    ancestors: tuple[Element, ...]


@dataclass(frozen=True)
class Page:
    """A rendered page as a reader's browser takes it apart."""

    elements: tuple[Element, ...]
    texts: tuple[Text, ...]
    # End tags that did not close the innermost open element.
    misnested: tuple[str, ...]


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.elements: list[Element] = []
        self.texts: list[Text] = []
        self.misnested: list[str] = []
        self._open: list[Element] = []

    def handle_starttag(self, tag, attrs):
        attributes = {name: value or "" for name, value in attrs}
        element = Element(tag, attributes, tuple(self._open))
        self.elements.append(element)
        if tag not in VOID_ELEMENTS:
            self._open.append(element)

    def handle_endtag(self, tag):
        if not self._open or self._open[-1].tag != tag:
            self.misnested.append(tag)
            return
        self._open.pop()

    def handle_data(self, data):
        if data.strip():
            self.texts.append(Text(data, tuple(self._open)))


def _parse(markup: str) -> Page:
    parser = _PageParser()
    parser.feed(markup)
    parser.close()
    return Page(tuple(parser.elements), tuple(parser.texts), tuple(parser.misnested))


def _squash(text: str) -> str:
    """Collapse whitespace, so wrapped markup compares equal to one-line data."""
    return " ".join(text.split())


def _matches(element: Element, selector: str) -> bool:
    """Whether *element* is the tag, or carries the ``.class``, *selector* names."""
    if selector.startswith("."):
        return selector[1:] in element.attributes.get("class", "").split()
    return element.tag == selector


def _elements(page: Page, tag: str, **attributes: str) -> list[Element]:
    """The *tag* elements that carry every one of *attributes*."""
    wanted = attributes.items()
    return [e for e in page.elements if e.tag == tag and wanted <= e.attributes.items()]


def _is_inside(text: Text, selector: str) -> bool:
    return any(_matches(ancestor, selector) for ancestor in text.ancestors)


def _is_visible(text: Text) -> bool:
    return _is_inside(text, "body") and not (
        _is_inside(text, "script") or _is_inside(text, "style")
    )


def _visible_text(page: Page) -> str:
    return _squash(" ".join(t.content for t in page.texts if _is_visible(t)))


def _text_inside(page: Page, selector: str) -> str:
    return _squash(" ".join(t.content for t in page.texts if _is_inside(t, selector)))


def _text_outside(page: Page, selector: str) -> str:
    outside = [
        t.content for t in page.texts if _is_visible(t) and not _is_inside(t, selector)
    ]
    return _squash(" ".join(outside))


def _texts_of(page: Page, selector: str) -> list[str]:
    """The text nodes that sit directly in an element *selector* matches."""
    return [
        _squash(t.content)
        for t in page.texts
        if t.ancestors and _matches(t.ancestors[-1], selector)
    ]


_ENTITY = re.compile(r"&(?:[A-Za-z][A-Za-z0-9]*|#[0-9]+|#x[0-9A-Fa-f]+);")


def _entity_lookalikes(text: str) -> list[str]:
    """Entities still spelled out after the browser has decoded the markup once."""
    return _ENTITY.findall(text)


def _doubled_full_stops(text: str) -> list[str]:
    return re.findall(r"\S*\.\.\S*", text)


def _absent(expected: list[str], text: str) -> list[str]:
    return [item for item in expected if _squash(item) not in text]


def _present(unwanted: list[str], text: str) -> list[str]:
    return [item for item in unwanted if item in text]


def _not_appearing_once(expected: list[str], text: str) -> list[tuple[str, int]]:
    counts = [(item, text.count(_squash(item))) for item in expected]
    return [(item, count) for item, count in counts if count != 1]


def _panels(page: Page) -> list[tuple[str, str]]:
    """(label, text held) of every disclosure panel on the page."""
    panels = []
    for details in _elements(page, "details"):
        inside = [t for t in page.texts if any(a is details for a in t.ancestors)]
        label = [t.content for t in inside if _is_inside(t, "summary")]
        held = [t.content for t in inside if not _is_inside(t, "summary")]
        panels.append((_squash(" ".join(label)), _squash(" ".join(held))))
    return panels


_OUTCOMES_IN_LABEL = re.compile(r"(\d+) more outcomes?\b")


def _labels_miscounting(
    outcomes: list[str], panels: list[tuple[str, str]]
) -> list[str]:
    """Labels that state another number of *outcomes* than their panel holds."""
    return [
        label
        for label, held in panels
        if _outcomes_stated(label) != len(outcomes) - len(_absent(outcomes, held))
    ]


def _outcomes_stated(label: str) -> int:
    stated = _OUTCOMES_IN_LABEL.search(label)
    return int(stated.group(1)) if stated else 0


def _first_children(page: Page, tag: str) -> list[str]:
    """The tag of the first child element of every *tag* element."""
    return [
        child.tag
        for parent, child in zip(page.elements, page.elements[1:])
        if parent.tag == tag and child.ancestors[-1:] == (parent,)
    ]


def _headings_inside(page: Page, selector: str) -> list[str]:
    return [
        e.tag
        for e in page.elements
        if e.tag in HEADINGS and any(_matches(a, selector) for a in e.ancestors)
    ]


def _styles(page: Page) -> str:
    return "\n".join(t.content for t in page.texts if _is_inside(t, "style"))


def _script_blocks(page: Page, *, json_ld: bool) -> list[str]:
    """The structured data blocks, or the blocks the browser runs."""
    scripts = [
        (t.ancestors[-1], t.content) for t in page.texts if _is_inside(t, "script")
    ]
    return [
        content
        for script, content in scripts
        if (script.attributes.get("type") == "application/ld+json") == json_ld
    ]


def _script(page: Page) -> str:
    return "\n".join(_script_blocks(page, json_ld=False))


def _structured_data(page: Page) -> dict:
    (block,) = _script_blocks(page, json_ld=True)
    return json.loads(block)


def _meta(page: Page, name: str) -> str:
    (meta,) = _elements(page, "meta", name=name)
    return meta.attributes["content"]


def _head_metadata(page: Page) -> str:
    """What search engines and link previews read: description and structured data."""
    return _meta(page, "description") + json.dumps(
        _structured_data(page), ensure_ascii=False
    )


# Where a value can land, and how to read it back as a browser would.
PAGE_PARTS = {
    "text": _visible_text,
    "tab title": _tab_title,
    "attribute values": _attribute_values,
    "structured data": _structured_strings,
}

# Attributes whose value the browser fetches when it meets the element.
FETCHING_ATTRIBUTES = ("src", "srcset", "poster", "data")

# A quoted target is taken whole, so a ``url()`` written inside a data URI is
# not mistaken for a second fetch.
_CSS_URL = re.compile(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*))\s*\)""")


def _loads_beyond_the_page(page: Page) -> list[str]:
    """Everything the browser would fetch that is not carried in the page itself."""
    styles = _styles(page)
    fetched = [
        e.attributes[name]
        for e in page.elements
        for name in FETCHING_ATTRIBUTES
        if name in e.attributes
    ]
    fetched += [
        e.attributes["href"]
        for e in page.elements
        if e.tag == "link" and "href" in e.attributes
    ]
    fetched += ["".join(target) for target in _CSS_URL.findall(styles)]
    fetched += re.findall(r"@import\s+[\"']([^\"']+)", styles)
    fetched += re.findall(r"https?://[^\s\"']+", _script(page))
    return [target for target in fetched if not target.startswith("data:")]


_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)


def _blocks(css: str) -> list[tuple[str, str]]:
    """(prelude, body) of every top-level ``prelude { body }`` block in *css*."""
    blocks, depth, prelude_start, body_start = [], 0, 0, 0
    for position, character in enumerate(css):
        if character == "{":
            if depth == 0:
                prelude = _squash(css[prelude_start:position])
                body_start = position + 1
            depth += 1
        elif character == "}":
            depth -= 1
            if depth == 0:
                blocks.append((prelude, css[body_start:position]))
                prelude_start = position + 1
    return blocks


def _rules(css: str, *, for_print: bool) -> list[tuple[str, str]]:
    """(selector, declarations) of the style rules that apply on one medium.

    Keyframes are left out: they describe a passing state, not a resting one.
    """
    rules = []
    for prelude, body in _blocks(_CSS_COMMENT.sub("", css)):
        if prelude.startswith("@media"):
            if ("print" in prelude) == for_print:
                rules += _blocks(body)
        elif not prelude.startswith("@") and not for_print:
            rules.append((prelude, body))
    return rules


def _screen_rules(css: str) -> list[tuple[str, str]]:
    return _rules(css, for_print=False)


def _print_rules(css: str) -> list[tuple[str, str]]:
    return _rules(css, for_print=True)


def _declarations(body: str) -> set[tuple[str, str]]:
    pairs = (d.split(":", 1) for d in body.split(";") if ":" in d)
    return {
        (name.strip(), value.replace("!important", "").strip()) for name, value in pairs
    }


# Declarations that keep an element from being seen.
HIDING_DECLARATIONS = frozenset(
    {("opacity", "0"), ("visibility", "hidden"), ("display", "none")}
    | {("content-visibility", "hidden"), ("max-height", "0"), ("height", "0")}
)

# Selectors that may stay unseen on screen, because they hold no content.
UNSEEN_ON_SCREEN_BY_DESIGN = frozenset(
    {
        # The browser's own marker; the page draws its own.
        "summary::-webkit-details-marker",
        # A note addressed to the reader of a printout.
        ".print-only",
    }
)


def _selectors_hidden(rules: list[tuple[str, str]]) -> list[str]:
    return [
        selector
        for selector, body in rules
        if _declarations(body) & HIDING_DECLARATIONS
    ]


def _default_palette(css: str) -> dict[str, str]:
    """Custom property name -> hex color, as the stylesheet's ``:root`` sets them."""
    (root,) = [body for selector, body in _screen_rules(css) if selector == ":root"]
    return dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]{6})\b", root))


def _luminance(color: str) -> float:
    """Relative luminance of a ``#rrggbb`` color, as WCAG 2 defines it."""
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(color: str, other: str) -> float:
    lighter, darker = sorted((_luminance(color), _luminance(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)
