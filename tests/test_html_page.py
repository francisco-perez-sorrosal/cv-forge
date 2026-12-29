"""Tests for the public HTML page: what it holds and how it is built.

The page must read cleanly, carry every outcome the data holds, keep its
sections in the order a CV is read, and depend on neither script, browser
storage nor another origin to be read. Its looks are tested in
test_html_themes.py and the text it words itself in test_html_text.py.
"""

from __future__ import annotations

import re

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import Profile
from cv_forge.render.renderers import render_html
from tests.support.html_page import (
    ENTRY_LEVELS,
    Page,
    absent,
    doubled_full_stops,
    elements,
    entity_lookalikes,
    entries,
    entry_with_id,
    face_text,
    faces,
    first_children,
    head_metadata,
    headings_inside,
    ids,
    labelled_panels,
    labels_miscounting,
    links_within,
    loads_from_elsewhere,
    matching,
    meta_content,
    not_among,
    not_appearing_once,
    panel_label,
    panel_labels,
    panel_of,
    parent_level,
    parse_page,
    present,
    publications_listed,
    structured_data,
    stylesheet,
    text_inside,
    text_of,
    texts_within,
    visible_text,
)
from tests.support.html_page_data import (
    THESIS,
    page_holding,
    work_projects,
)
from tests.support.html_styles import screen_rules, selectors_hidden
from tests.support.typeset import (
    with_publications_of_any_year,
)

EN_DASH = "\u2013"

# --- The page, whatever the data ---

PAGE_VARIANTS = ("enriched", "plain")

# Selectors that may stay unseen on screen, because they hold no content.
UNSEEN_ON_SCREEN_BY_DESIGN = frozenset(
    {
        # The browser's own marker; the page draws its own.
        "summary::-webkit-details-marker",
        # A note addressed to the reader of a printout.
        ".print-only",
        # The attribute itself. Only the script-run tools of the trail carry
        # it, which `test_only_the_script_run_tools_wait_for_script` pins.
        "[hidden]",
    }
)

# The tiles in the order a CV is read. One order, in the markup, for every
# theme: a section the data leaves empty has no tile and the rest keep theirs.
SECTION_ORDER = (
    "profile",
    "experience",
    "research",
    "patents",
    "skills",
    "education",
    "courses",
    "leadership",
    "activities",
    "languages",
    "interests",
)


def in_reading_order(section_ids: list[str]) -> list[str]:
    """*section_ids* as the page must order them."""
    return [section for section in SECTION_ORDER if section in section_ids]


def tile_ids(page: Page) -> list[str]:
    return [tile.attributes["id"] for tile in entries(page, level=1)]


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
        role_and_project_panels = labelled_panels(page, levels=(2, 3))
        assert labels_miscounting(outcomes, role_and_project_panels) == []

    def test_every_publication_is_in_the_publication_list(self, page, store):
        papers = [p.name for p in store.resume.publications]
        assert sorted(publications_listed(page)) == sorted(papers)

    def test_page_loads_nothing_from_another_origin(self, page):
        assert loads_from_elsewhere(page) == []

    def test_no_style_rule_hides_content_on_screen(self, page):
        hidden = selectors_hidden(screen_rules(stylesheet(page)))
        assert set(hidden) <= UNSEEN_ON_SCREEN_BY_DESIGN

    def test_only_the_script_run_tools_wait_for_script(self, page):
        waiting = matching(page, "[hidden]")
        assert [e.attributes.get("class") for e in waiting] == ["trail-tools"]

    def test_tools_that_wait_for_script_hold_only_controls(self, page):
        (tools,) = matching(page, "[hidden]")
        labels = [text_of(page, button) for button in elements(page, "button")]
        assert text_of(page, tools) == " ".join(labels)

    def test_every_panel_is_a_native_disclosure_led_by_its_summary(self, page):
        leading = first_children(page, "details")
        assert leading, "expected the page to hold at least one panel"
        assert set(leading) == {"summary"}

    def test_every_panel_belongs_to_an_entry_with_a_level(self, page):
        owners = [details.ancestors[-1] for details in elements(page, "details")]
        levels = {owner.attributes.get("data-level") for owner in owners}
        assert levels <= {str(level) for level in ENTRY_LEVELS}

    def test_every_tile_opens(self, page):
        never_open = [
            tile.attributes["id"]
            for tile in entries(page, level=1)
            if panel_of(page, tile) is None
        ]
        assert never_open == []

    def test_every_entry_sits_one_level_below_the_entry_around_it(self, page):
        misplaced = [
            entry.attributes["id"]
            for entry in entries(page)
            if int(entry.attributes["data-level"]) != parent_level(entry) + 1
        ]
        assert misplaced == []

    def test_every_panel_control_is_named_by_its_heading_and_its_label(self, page):
        named = [
            summary.attributes.get("aria-labelledby")
            for summary in elements(page, "summary")
        ]
        expected = [
            f"{summary.ancestors[-2].attributes['id']}-title {summary.attributes['id']}"
            for summary in elements(page, "summary")
        ]
        assert named == expected

    def test_headings_stay_outside_panel_summaries(self, page):
        # Some screen readers drop the heading role of a summary's children.
        assert headings_inside(page, "summary") == []

    def test_no_id_is_used_twice(self, page):
        used = ids(page)
        assert sorted(used) == sorted(dict.fromkeys(used))

    def test_every_role_and_project_keeps_the_id_the_data_gives_it(self, page, store):
        given = [w.id for w in store.resume.work]
        given += [project.id for project in work_projects(store)]
        below_tiles = entries(page, level=2) + entries(page, level=3)
        assert sorted(e.attributes["id"] for e in below_tiles) == sorted(given)

    def test_every_listed_entry_keeps_the_id_the_data_gives_it(self, page, store):
        resume = store.resume
        listed = [*resume.publications, *resume.patents, *resume.education]
        listed += [*resume.certificates, *resume.languages]
        assert not_among([entry.id for entry in listed], ids(page)) == []

    def test_every_link_inside_the_page_leads_somewhere(self, page):
        targets = [
            link.attributes["href"][1:]
            for link in elements(page, "a")
            if link.attributes.get("href", "").startswith("#")
        ]
        assert not_among(targets, ids(page)) == []

    def test_tiles_come_in_the_order_a_cv_is_read(self, page):
        assert tile_ids(page) == in_reading_order(tile_ids(page))

    def test_trail_lists_the_tiles_in_the_same_order(self, page):
        index = [link.attributes["href"] for link in links_within(page, ".trail-index")]
        assert index == [f"#{tile}" for tile in tile_ids(page)]

    def test_contact_details_stay_out_of_the_head_metadata(self, page, store):
        info = store.resume.personal_info
        private = [info.email, info.phone, info.location.postal_code]
        assert present([p for p in private if p], head_metadata(page)) == []

    def test_email_address_and_phone_number_stay_off_the_page(self, store):
        info = store.resume.personal_info
        private = [detail for detail in (info.email, info.phone) if detail]
        assert present(private, render_html(store)) == []

    def test_structured_data_links_only_to_profiles_the_page_shows(self, page):
        shown = [link.attributes.get("href", "") for link in elements(page, "a")]
        linked = structured_data(page)["mainEntity"].get("sameAs", [])
        assert not_among(linked, shown) == []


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

    def test_every_section_of_the_cv_has_its_tile(self, page):
        assert tile_ids(page) == list(SECTION_ORDER)

    def test_roles_run_newest_first(self, page, store):
        started = {w.id: w.start_date for w in store.resume.work}
        experience = panel_of(page, entry_with_id(page, "experience"))
        in_experience = [
            started[role.attributes["id"]]
            for role in entries(page, level=2)
            if any(ancestor is experience for ancestor in role.ancestors)
        ]
        assert in_experience == sorted(in_experience, reverse=True)


# --- Section order ---


class TestSectionOrder:
    def test_showcase_page_orders_the_sections_it_has(self, page):
        assert tile_ids(page) == [
            "profile",
            "experience",
            "research",
            "patents",
            "skills",
            "education",
            "activities",
            "languages",
        ]

    def test_resume_with_every_section_gets_every_tile_in_order(
        self, minimal_resume, minimal_semantics
    ):
        full, _ = page_holding("", minimal_resume, minimal_semantics, enrich=True)
        assert tile_ids(full) == list(SECTION_ORDER)

    def test_tiles_are_numbered_in_the_order_they_come(self, page):
        numbers = [tile.attributes["data-ref"] for tile in entries(page, level=1)]
        assert numbers == ["01", "02", "03", "04", "05", "06", "07", "08"]

    def test_section_the_data_leaves_empty_has_no_tile(self, minimal_store):
        page = parse_page(render_html(minimal_store))
        left_empty = ["courses", "leadership", "interests"]
        assert not_among(left_empty, tile_ids(page)) == left_empty


# --- The intro ---


@pytest.fixture
def dated_page(showcase_store) -> Page:
    """The showcase page of a release whose tag says what day it is."""
    return parse_page(render_html(showcase_store, release_tag="2026.09.14"))


class TestIntro:
    def test_ask_me_stands_in_for_the_email_address_and_phone_number(self, page):
        assert "Contact Ask me" in texts_within(page, ".fact")

    def test_ask_me_links_to_the_profile_for_getting_in_touch(self, page):
        contact = [
            link.attributes.get("href")
            for link in matching(page, ".fact-text")
            if text_of(page, link) == "Ask me"
        ]
        assert contact == ["https://linkedin.com/in/test"]

    @pytest.mark.parametrize(
        "fact",
        [
            f"Latest Senior Engineer Acme Corp · Jun{EN_DASH}Dec 2022",
            f"Before Test University 2018{EN_DASH}2020 · Researcher",
            f"Ph.D. Computer Science Test University · 2014{EN_DASH}2018",
            "Based in Boston, MA",
        ],
    )
    def test_facts_are_read_off_the_data(self, page, fact):
        assert fact in texts_within(page, ".fact")

    def test_intro_opens_with_the_first_sentences_of_the_summary(self, page):
        assert texts_within(page, ".intro-lede") == [
            "I build widgets. I also parse them."
        ]

    def test_career_line_marks_each_employer_where_it_first_appears(self, page):
        assert texts_within(page, ".career-line") == [
            "2018 Test University 2019 Acme Corp"
        ]

    def test_name_is_the_one_top_heading(self, page):
        assert texts_within(page, "h1") == ["Test Candidate"]

    def test_pdf_link_sits_with_the_profile_links(self, page):
        assert texts_within(page, ".intro-links") == ["CV as PDF GitHub LinkedIn"]


class TestKeyFigures:
    def test_key_figures_count_what_the_data_holds(self, dated_page):
        assert texts_within(dated_page, ".key-figures") == [
            "Key figures 42 citations 1 publication 1 patent granted "
            "8 years since the first role"
        ]

    def test_years_in_the_field_need_a_dated_release(self, page):
        # The renderer reads no clock: only a release tag says what year it is.
        assert texts_within(page, ".key-figures") == [
            "Key figures 42 citations 1 publication 1 patent granted"
        ]

    def test_each_key_figure_links_to_where_it_comes_from(self, dated_page):
        sources = [
            link.attributes["href"] for link in links_within(dated_page, ".key-figures")
        ]
        assert sources == [
            "#publications",
            "#publications",
            "#patents",
            "#work-testuni-2020",
        ]


@pytest.mark.integration
class TestKeyFiguresOnRealData:
    def test_key_figures_match_the_data(self, real_store):
        resume = real_store.resume
        page = parse_page(render_html(real_store))
        assert texts_within(page, ".key-figure-value") == [
            str(sum(p.citations for p in resume.publications)),
            str(len(resume.publications)),
            str(len(resume.patents)),
        ]


# --- Tiles and their highlights ---


class TestTiles:
    @pytest.mark.parametrize(
        ("tile", "face"),
        [
            pytest.param(
                "experience",
                f"Experience Latest Senior Engineer Acme Corp · Jun{EN_DASH}Dec 2022 "
                f"2019{EN_DASH}2022 Acme Corp Engineer to Senior Engineer · 2 roles",
                id="latest role, then the employer with most roles",
            ),
            pytest.param(
                "research",
                "Research and publications 42 citations Deep NLP for Widgets ACL 2019",
                id="most cited paper",
            ),
            pytest.param(
                "patents",
                "Patents 2022 Widget Generation Method granted",
                id="patents by title",
            ),
            pytest.param(
                "education",
                f"Education 2014{EN_DASH}2018 Ph.D., Computer Science Test University",
                id="first degree",
            ),
            pytest.param("languages", "Languages English native", id="languages"),
            pytest.param("profile", "Profile and goals", id="short summary"),
        ],
    )
    def test_tile_shows_its_title_and_highlights_before_it_opens(
        self, page, tile, face
    ):
        assert face_text(page, entry_with_id(page, tile)) == face

    @pytest.mark.parametrize(
        ("tile", "label"),
        [
            ("experience", f"2 roles · 2019{EN_DASH}2022"),
            ("research", "1 role · 1 publication · 42 citations"),
            ("patents", "1 patent granted"),
            ("education", "1 qualification"),
            ("languages", "1 language"),
            ("profile", "Full profile"),
        ],
    )
    def test_tile_control_says_what_the_section_holds(self, page, tile, label):
        assert panel_label(page, entry_with_id(page, tile)) == label

    def test_profile_tile_holds_the_whole_summary(self, page):
        profile = panel_of(page, entry_with_id(page, "profile"))
        assert text_of(page, profile) == (
            "Full profile I build widgets. I also parse them."
        )

    @pytest.mark.parametrize(
        ("tile", "levels"), [("experience", "3"), ("research", "3"), ("patents", "1")]
    )
    def test_tile_says_how_many_levels_open_under_it(self, page, tile, levels):
        assert entry_with_id(page, tile).attributes["data-depth"] == levels


# --- The rules that pick what a tile and a row say ---


def page_of(resume, semantics) -> Page:
    return parse_page(render_html(ResumeStore(resume, semantics)))


class TestTileRules:
    def test_skills_tile_takes_a_word_from_each_line_of_an_area(self, page):
        assert "Programming Python, PyTorch, Java, TensorFlow" in face_text(
            page, entry_with_id(page, "skills")
        )

    def test_profile_tile_leads_with_the_sentence_naming_the_headline_role(
        self, minimal_resume, minimal_semantics
    ):
        summary = (
            "I build widgets. I also parse them. As a tester, I test them. "
            "As a Senior Engineer, I lead the team."
        )
        info = minimal_resume.personal_info.model_copy(update={"summary": summary})
        page = page_of(
            minimal_resume.model_copy(update={"personal_info": info}), minimal_semantics
        )
        assert face_text(page, entry_with_id(page, "profile")) == (
            "Profile and goals As a Senior Engineer, I lead the team."
        )

    def test_profile_tile_falls_back_to_the_sentence_after_the_opening(
        self, minimal_resume, minimal_semantics
    ):
        summary = "I build widgets. I also parse them. As a tester, I test them."
        info = minimal_resume.personal_info.model_copy(update={"summary": summary})
        page = page_of(
            minimal_resume.model_copy(update={"personal_info": info}), minimal_semantics
        )
        assert face_text(page, entry_with_id(page, "profile")) == (
            "Profile and goals As a tester, I test them."
        )

    def test_degree_does_not_repeat_a_field_its_title_names(
        self, minimal_resume, minimal_semantics
    ):
        certificate = minimal_resume.education[0].model_copy(
            update={"study_type": "Certificate in Education", "area": "Education"}
        )
        page = page_of(
            minimal_resume.model_copy(update={"education": [certificate]}),
            minimal_semantics,
        )
        assert texts_within(page, ".degree-name") == ["Certificate in Education"]

    def test_degree_begun_before_the_first_role_says_its_start_is_cut(
        self, minimal_resume, minimal_semantics
    ):
        early = minimal_resume.education[0].model_copy(update={"start_date": "1990"})
        page = page_of(
            minimal_resume.model_copy(update={"education": [early]}), minimal_semantics
        )
        (degree,) = matching(page, ".degree")
        assert degree.attributes["style"].endswith(";--cut-start:1")


class TestSkillLevels:
    """The fixture rates 'ML' expert and 'Systems Engineering' advanced."""

    @staticmethod
    def page_with_lines(resume, semantics, *names: str) -> Page:
        lines = [
            line.model_copy(update={"name": name})
            for name, line in zip(names, resume.skills[0].skills, strict=True)
        ]
        group = resume.skills[0].model_copy(update={"skills": lines})
        return page_of(resume.model_copy(update={"skills": [group]}), semantics)

    def test_levels_are_printed_when_every_line_has_one(
        self, minimal_resume, minimal_semantics
    ):
        page = self.page_with_lines(
            minimal_resume, minimal_semantics, "ML", "Systems Engineering"
        )
        assert texts_within(page, ".skill-level") == ["Expert", "Advanced"]

    def test_no_level_is_printed_when_a_line_has_none(
        self, minimal_resume, minimal_semantics
    ):
        page = self.page_with_lines(minimal_resume, minimal_semantics, "ML", "Tools")
        assert texts_within(page, ".skill-level") == []


class TestTrailLinks:
    def test_trail_carries_the_typeset_pdf(self, page):
        (pdf,) = matching(page, ".trail-pdf")
        assert pdf.attributes["href"] == "https://example.com/cv.pdf"

    def test_trail_has_no_pdf_link_when_the_data_names_none(self, minimal_store):
        assert matching(parse_page(render_html(minimal_store)), ".trail-pdf") == []


class TestFooter:
    def test_footer_links_the_data_the_page_is_generated_from(self, page):
        assert "Generated from Test's structured CV data" in text_inside(page, "footer")
        sources = [
            link.attributes["href"]
            for link in links_within(page, "footer")
            if text_of(page, link) == "Test's structured CV data"
        ]
        assert sources == ["https://github.com/francisco-perez-sorrosal/cv"]


class TestTwoPageCv:
    @pytest.fixture
    def page(self, minimal_resume, minimal_semantics) -> Page:
        info = minimal_resume.personal_info
        documents = [
            Profile(network="CV PDF", url="https://example.com/cv.pdf"),
            Profile(network="Two-page CV PDF", url="https://example.com/2.pdf"),
        ]
        resume = minimal_resume.model_copy(
            update={
                "personal_info": info.model_copy(
                    update={"profiles": [*info.profiles, *documents]}
                )
            }
        )
        return parse_page(render_html(ResumeStore(resume, minimal_semantics)))

    def test_short_cv_comes_first_and_the_full_one_second(self, page):
        first, second, *_ = links_within(page, ".intro-links")
        assert (text_of(page, first), first.attributes["href"]) == (
            "Two-page CV",
            "https://example.com/2.pdf",
        )
        assert text_of(page, second) == "Full CV as PDF"

    def test_trail_opens_the_short_cv(self, page):
        (pdf,) = matching(page, ".trail-pdf")
        assert pdf.attributes["href"] == "https://example.com/2.pdf"
        assert pdf.attributes["aria-label"] == "Two-page CV as PDF"

    def test_documents_are_not_given_as_profiles_of_the_person(self, page):
        same_as = structured_data(page)["mainEntity"]["sameAs"]
        assert [url for url in same_as if url.endswith(".pdf")] == []


# --- The page on the wire ---


class TestPageWeight:
    def test_page_carries_none_of_its_templates_layout(self, minimal_store):
        lines = render_html(minimal_store).splitlines()
        layout = [
            line for line in lines if line != line.strip() or line in ("", "/**/")
        ]
        assert layout == []


# --- Roles, their outcomes and their panels ---


class TestRoleEntries:
    def test_role_names_its_team_beside_the_title(self, page):
        assert "Senior Engineer, Search Quality" in texts_within(page, "h3")

    def test_month_dates_read_as_month_names(self, page):
        assert f"Jun{EN_DASH}Dec 2022" in texts_within(page, ".entry-period")

    def test_role_names_its_employer_before_its_dates(self, page):
        assert f"Acme Corp Jun{EN_DASH}Dec 2022" in texts_within(page, ".entry-meta")

    def test_role_tags_are_listed_one_by_one(self, page):
        role = entry_with_id(page, "work-acme-2023")
        assert "Tech Lead ML Engineer" in face_text(page, role)

    def test_each_project_leads_with_an_outcome_on_the_face_of_its_role(self, page):
        leading = [
            "Cut build time by 40%.",
            "Raised precision & recall by 5%.",
            "Adopted by 12 teams.",
        ]
        role = entry_with_id(page, "work-acme-2023")
        assert absent(leading, face_text(page, role)) == []

    @pytest.mark.parametrize(
        ("project", "waiting"),
        [
            ("proj-widget", "Won the tooling award."),
            ("proj-ranker", "Retired two legacy models."),
        ],
    )
    def test_outcomes_beyond_the_third_wait_in_their_project_panel(
        self, page, project, waiting
    ):
        panel = panel_of(page, entry_with_id(page, project))
        assert waiting in text_of(page, panel)

    @pytest.mark.parametrize(
        ("project", "row"),
        [
            ("proj-widget", "Goal Cut the build time of widgets."),
            ("proj-widget", "Approach Compiles widgets ahead of time."),
            ("proj-ranker", "Goal Rank widgets by relevance."),
            ("proj-widget", "Notes Launched v1.0."),
            ("proj-widget", "Stack python ml"),
        ],
    )
    def test_goals_and_methods_are_one_action_inside_their_project(
        self, page, project, row
    ):
        panel = panel_of(page, entry_with_id(page, project))
        assert row in text_of(page, panel)

    def test_unlabelled_description_leads_its_project_panel(self, page):
        panel = panel_of(page, entry_with_id(page, "proj-farm"))
        assert text_of(page, panel) == "description Runs every build."

    def test_summary_stands_in_only_for_a_role_without_outcomes(self, page):
        text = visible_text(page)
        assert "Kept the build farm running." in text
        assert "Tech lead for ranking." not in text

    @pytest.mark.parametrize(
        "label",
        [
            "2 projects: 2 more outcomes, goals, descriptions, stack",
            "1 project: descriptions",
            "1 project: goals, descriptions",
        ],
    )
    def test_role_panel_label_says_what_it_holds_and_how_much(self, page, label):
        assert label in panel_labels(page, level=2)

    @pytest.mark.parametrize(
        ("project", "label"),
        [
            ("proj-widget", "goal, approach, 1 outcome, notes, stack"),
            ("proj-ranker", "goal, 1 outcome, stack"),
            ("proj-farm", "description"),
            ("proj-thesis", "goal, description"),
        ],
    )
    def test_project_panel_label_says_what_it_holds(self, page, project, label):
        assert panel_label(page, entry_with_id(page, project)) == label

    def test_role_without_projects_has_nothing_to_open(self, minimal_store):
        page = parse_page(render_html(minimal_store))
        assert panel_of(page, entry_with_id(page, "work-testuni-2020")) is None

    def test_figures_in_outcomes_are_wrapped_for_marking(self, page):
        role = entry_with_id(page, "work-acme-2023")
        marked = [
            text_of(page, figure)
            for figure in matching(page, ".figure")
            if any(ancestor is role for ancestor in figure.ancestors)
        ]
        assert marked == ["40%", "5%", "12"]

    def test_dated_entry_carries_its_place_on_the_career_scale(self, page):
        role = entry_with_id(page, "work-acme-2019")
        placed = re.fullmatch(
            r"--from:(0\.\d{4});--to:(0\.\d{4})", role.attributes["style"]
        )
        assert placed and float(placed[1]) < float(placed[2])

    def test_degree_names_the_thesis_written_for_it(self, page):
        assert THESIS in text_inside(page, ".degree")

    def test_thesis_stays_on_the_page_without_the_overlay(self, showcase_store):
        page = parse_page(render_html(showcase_store, enrich=False))
        assert THESIS in faces(page, level=3)
        assert THESIS not in text_inside(page, ".degree")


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
        assert "Widgets Without a Date Widget Workshop" in texts_within(
            page, ".publication"
        )

    def test_publication_shows_venue_citations_and_source(self, page):
        assert (
            "Deep NLP for Widgets ACL 2019 42 citations From Widget Builder"
            in texts_within(page, ".publication")
        )

    def test_date_follows_a_venue_that_does_not_state_it(
        self, minimal_resume, minimal_semantics
    ):
        paper = minimal_resume.publications[0].model_copy(
            update={"publisher": "Journal of Widgets", "release_date": "2021"}
        )
        resume = minimal_resume.model_copy(update={"publications": [paper]})
        page = parse_page(render_html(ResumeStore(resume, minimal_semantics)))
        assert texts_within(page, ".publication-date") == ["2021"]

    def test_date_the_venue_states_is_not_printed_again(self, page):
        assert texts_within(page, ".publication-date") == []

    def test_publication_links_to_the_project_it_came_from(self, page):
        sources = [
            link.attributes["href"]
            for link in links_within(page, ".publication-source")
        ]
        assert sources == ["#proj-widget"]

    def test_publication_carries_its_share_of_the_most_cited(self, page):
        shares = [paper.attributes["style"] for paper in matching(page, ".publication")]
        assert shares == ["--share:0.0000", "--share:1.0000", "--share:0.0000"]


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
