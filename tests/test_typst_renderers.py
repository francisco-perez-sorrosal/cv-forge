"""Tests for Typst rendering: filters, full CV, and tailored CV."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import (
    BookReview,
    Certificate,
    Conference,
    EntryId,
    Interest,
    LeadershipCategory,
    LeadershipItem,
    Membership,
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
from cv_forge.models.tailoring import (
    EntryEmphasis,
    SectionDirective,
    TailoringSpec,
)
from cv_forge.render.renderers import (
    _typst_escape_filter,
    _typst_period_filter,
    render_tailored_typst,
    render_typst,
)

# --- Typst escape filter ---


class TestTypstEscapeFilter:
    def test_escapes_hash(self):
        assert _typst_escape_filter("#set") == "\\#set"

    def test_escapes_dollar(self):
        assert _typst_escape_filter("$x$") == "\\$x\\$"

    def test_escapes_at(self):
        assert _typst_escape_filter("@ref") == "\\@ref"

    def test_escapes_angle_brackets(self):
        assert _typst_escape_filter("<label>") == "\\<label\\>"

    def test_plain_text_unchanged(self):
        assert _typst_escape_filter("Hello world") == "Hello world"

    def test_mixed_special_chars(self):
        result = _typst_escape_filter("Use #func with $math and @cite")
        assert "\\#func" in result
        assert "\\$math" in result
        assert "\\@cite" in result

    def test_empty_string(self):
        assert _typst_escape_filter("") == ""


# --- Typst period filter ---


class TestTypstPeriodFilter:
    def test_year_range(self):
        obj = SimpleNamespace(start_date="2020", end_date="2023")
        assert _typst_period_filter(obj) == "2020--2023"

    def test_no_end_date(self):
        obj = SimpleNamespace(start_date="2020", end_date="")
        assert _typst_period_filter(obj) == "2020--Now"

    def test_no_start_date(self):
        obj = SimpleNamespace(start_date="", end_date="2023")
        assert _typst_period_filter(obj) == ""

    def test_same_year_only(self):
        obj = SimpleNamespace(start_date="2022", end_date="2022")
        assert _typst_period_filter(obj) == "2022"

    def test_same_year_with_months(self):
        obj = SimpleNamespace(start_date="2022-06", end_date="2022-12")
        assert _typst_period_filter(obj) == "Jun--Dec 2022"

    def test_cross_year_with_months(self):
        obj = SimpleNamespace(start_date="2021-03", end_date="2023-09")
        assert _typst_period_filter(obj) == "Mar 2021--Sep 2023"

    def test_start_month_end_year_only(self):
        obj = SimpleNamespace(start_date="2021-06", end_date="2023")
        assert _typst_period_filter(obj) == "Jun 2021--2023"


# --- render_typst ---


class TestRenderTypst:
    def test_render_typst_produces_output(self, minimal_store):
        output = render_typst(minimal_store)
        assert len(output) > 0

    def test_render_typst_has_moderner_cv_import(self, minimal_store):
        output = render_typst(minimal_store)
        assert '#import "@preview/moderner-cv' in output

    def test_render_typst_has_candidate_name(self, minimal_store):
        output = render_typst(minimal_store)
        first_name = minimal_store.resume.personal_info.name.split()[0]
        last_name = minimal_store.resume.personal_info.name.split()[-1]
        assert first_name in output
        assert last_name in output

    def test_render_typst_has_sections(self, minimal_store):
        output = render_typst(minimal_store)
        assert "= Professional Experience" in output

    def test_render_typst_enrich_default(self, minimal_store):
        output = render_typst(minimal_store, enrich=True)
        # Enriched output includes project cross-references (published-as, patented-as)
        assert "Published:" in output or "Patent:" in output

    def test_render_typst_enrich_false(self, minimal_store):
        output = render_typst(minimal_store, enrich=False)
        # Non-enriched output omits project cross-references
        assert "Published:" not in output
        assert "Patent:" not in output


# --- render_tailored_typst ---


class TestRenderTailoredTypst:
    def _make_spec(self, **overrides) -> TailoringSpec:
        """Build a TailoringSpec with sensible defaults, overridable per-test."""
        defaults = {
            "job_title": "Test Role",
            "section_order": [
                SectionDirective(
                    section_name="Professional Experience",
                    include=True,
                    position=0,
                ),
            ],
        }
        defaults.update(overrides)
        return TailoringSpec(**defaults)

    def test_render_tailored_typst_basic(self, minimal_store):
        spec = self._make_spec()
        output = render_tailored_typst(minimal_store, spec)
        assert len(output) > 0
        assert '#import "@preview/moderner-cv' in output
        assert "= Professional Experience" in output

    def test_render_tailored_typst_section_filtering(self, minimal_store):
        spec = self._make_spec()
        output = render_tailored_typst(minimal_store, spec)
        assert "= Skills" not in output
        assert "= Education" not in output
        assert "= Languages" not in output

    def test_render_tailored_typst_profile_override(self, minimal_store):
        spec = self._make_spec(
            section_order=[
                SectionDirective(
                    section_name="Profile and Goals",
                    include=True,
                    position=0,
                ),
            ],
            profile_override="Custom profile text for testing",
        )
        output = render_tailored_typst(minimal_store, spec)
        assert "Custom profile text for testing" in output

    def test_render_tailored_typst_entry_omission(self, minimal_store):
        spec = self._make_spec(
            entry_emphasis=[
                EntryEmphasis(
                    entry_id="work-acme-2023", weight=0, reason="Not relevant"
                ),
            ],
        )
        output = render_tailored_typst(minimal_store, spec)
        # "Acme Corp" is unique to the work entry (not in preamble personal data)
        assert "Acme Corp" not in output
        # The work entry's project should also be absent
        assert "Widget Builder" not in output


# --- moderner-cv 0.2.1 contract ---

# Every parameter moderner-cv 0.2.1 declares. The function has no argument
# sink, so any other named argument fails the compile.
MODERNER_CV_PARAMETERS = frozenset(
    {
        "name",
        "subtitle",
        "social",
        "color",
        "subtitle-color",
        "socials-color",
        "emphasize-header",
        "lang",
        "font",
        "image",
        "image-frame-stroke",
        "paper",
        "margin",
        "show-footer",
    }
)

# cv-entry and cv-entry-multiline declare these three and join title and
# employer with the positional descriptions. Their sink swallows any other
# named argument without rendering it, and leaving out a joined one prints a
# dangling separator.
CV_ENTRY_PARAMETERS = frozenset({"date", "title", "employer"})
CV_ENTRY_JOINED_PARAMETERS = frozenset({"title", "employer"})
CV_ENTRY_FUNCTIONS = ("#cv-entry", "#cv-entry-multiline")

DOCUMENT_SETUP = "#show: moderner-cv.with"

# The right-hand column of the moderncv layout: an empty label, then content.
RIGHT_COLUMN_OPEN = "#cv-line[]["
RIGHT_COLUMN_CLOSE = "]"

RENDER_VARIANTS = ("full", "plain", "tailored")

# Bounds a stalled package download.
TYPST_TIMEOUT_SECONDS = 120

EVERY_SECTION = (
    "Profile and Goals",
    "Professional Experience",
    "Patents",
    "Academic Research Experience",
    "Skills",
    "Courses and Certifications",
    "Education",
    "Leadership & Communication",
    "Languages",
    "Other Activities Related to CS",
    "Hobbies and Interests",
)


class CallContract:
    """What every Typst render must satisfy; a subclass supplies ``source``."""

    def test_document_compiles(self, source, tmp_path, typst_package_cache):
        result = _compile_typst(source, tmp_path, typst_package_cache)
        assert result.returncode == 0, result.stderr

    def test_document_setup_passes_only_declared_parameters(self, source):
        setup_calls = _named_arguments(source, DOCUMENT_SETUP)
        assert len(setup_calls) == 1
        assert _undeclared(setup_calls, MODERNER_CV_PARAMETERS) == set()

    def test_entries_name_only_date_title_and_employer(self, source):
        entries = _entry_arguments(source)
        assert entries, "expected at least one cv-entry call"
        assert _undeclared(entries, CV_ENTRY_PARAMETERS) == set()

    def test_entries_always_name_title_and_employer(self, source):
        assert _entries_missing(source, CV_ENTRY_JOINED_PARAMETERS) == []

    def test_bulleted_content_sits_in_the_right_column(self, source):
        # A bare list starts at the page margin, left of the date column.
        assert "\n- " in source, "expected the render to contain bullets"
        assert _bullets_outside_the_right_column(source) == []


class TestCallContractOnFixtureData(CallContract):
    @pytest.fixture(params=RENDER_VARIANTS)
    def source(self, request, minimal_store) -> str:
        return _typst_sources(minimal_store)[request.param]

    def test_document_setup_carries_name_and_professional_title(self, source):
        assert "name: [Test Candidate]" in source
        assert "subtitle: [Senior Engineer]" in source

    def test_contact_details_travel_in_the_social_dictionary(
        self, minimal_resume, minimal_semantics
    ):
        personal_info = minimal_resume.personal_info.model_copy(
            update={
                "url": "https://example.com/",
                "profiles": [
                    Profile(network="GitHub", username="octo"),
                    Profile(network="LinkedIn", username="octo-in"),
                ],
            }
        )
        resume = minimal_resume.model_copy(update={"personal_info": personal_info})
        source = render_typst(ResumeStore(resume, minimal_semantics))

        (social,) = re.findall(
            r"^  social: \(\n(.*?)^  \),", source, re.MULTILINE | re.DOTALL
        )
        assert (
            'contact: ("envelope", "https://linkedin.com/in/octo-in", "Ask me"),'
            in social
        )
        assert 'github: "octo",' in social
        assert 'linkedin: "octo-in",' in social
        assert 'homepage: ("globe", "https://example.com/", "example.com"),' in social

    def test_email_address_stays_out_of_the_document(self, source):
        assert "test@example.com" not in source

    def test_profile_without_username_is_left_out(self, source):
        # The fixture profiles carry a URL only; an empty handle would render
        # as an icon with no text.
        assert "github:" not in source
        assert "linkedin:" not in source

    def test_cross_references_are_nested_under_their_project(self, minimal_store):
        source = render_typst(minimal_store, enrich=True)
        references = re.findall(r"^.*(?:Published|Patent):.*$", source, re.MULTILINE)
        nested = re.findall(r"^  - (?:Published|Patent):.*$", source, re.MULTILINE)
        assert references, "the fixture should link a project to its publication"
        assert nested == references


class TestCallContractOnFullyPopulatedData(CallContract):
    """Fills the optional sections and fields the minimal fixture leaves empty."""

    @pytest.fixture(params=RENDER_VARIANTS)
    def source(self, request, minimal_resume, minimal_semantics) -> str:
        store = ResumeStore(
            _fully_populated(minimal_resume), _with_presentation(minimal_semantics)
        )
        return _typst_sources(store)[request.param]


@pytest.mark.integration
class TestCallContractOnRealData(CallContract):
    @pytest.fixture(params=RENDER_VARIANTS)
    def source(self, request, real_store) -> str:
        return _typst_sources(real_store)[request.param]


@pytest.fixture
def typst_package_cache(request) -> Path:
    """Downloaded Typst packages, kept in the pytest cache between local runs."""
    return request.config.cache.mkdir("typst-packages")


def _compile_typst(
    source: str, workdir: Path, package_cache: Path
) -> subprocess.CompletedProcess[str]:
    """Compile *source* the way a bare CI runner would.

    System fonts and locally installed packages are ignored, so the outcome does
    not depend on the machine. The first compile on an empty *package_cache*
    needs the network and fails without it: this check never skips.
    """
    document = workdir / "cv.typ"
    document.write_text(source, encoding="utf-8")
    command = [
        "typst",
        "compile",
        "--ignore-system-fonts",
        f"--package-path={workdir / 'local-packages'}",
        f"--package-cache-path={package_cache}",
        str(document),
        str(workdir / "cv.pdf"),
    ]
    return subprocess.run(
        command, capture_output=True, text=True, timeout=TYPST_TIMEOUT_SECONDS
    )


def _fully_populated(resume: Resume) -> Resume:
    """*resume* plus the sections, contact details and entry fields it lacks."""
    personal_info = resume.personal_info.model_copy(
        update={
            # The characters the escape filter handles, in running text.
            "summary": "Builds C# tools <fast> @ $0 cost.",
            "url": "https://example.com/",
            "profiles": [
                Profile(network="GitHub", username="octo"),
                Profile(network="LinkedIn", username="octo-in"),
            ],
        }
    )
    highlights_only = WorkEntry(
        id=EntryId("work-acme-2016"),
        institution_id=EntryId("inst-acme"),
        position="Engineer",
        location="Remote",
        start_date="2016",
        end_date="2017",
        highlights=["Shipped v1."],
    )
    goal_driven = WorkEntry(
        id=EntryId("work-acme-2012"),
        institution_id=EntryId("inst-acme"),
        position="Developer",
        start_date="2012",
        end_date="2015",
        projects=[
            Project(
                id=EntryId("proj-search"),
                name="Search",
                goal="Find widgets.",
                description="Index them.",
                description_label="Approach",
                achievements=["Faster.", "Smaller."],
            ),
        ],
    )
    education = [
        entry.model_copy(update={"location": "Boston"}) for entry in resume.education
    ]
    return resume.model_copy(
        update={
            "personal_info": personal_info,
            "work": [*resume.work, highlights_only, goal_driven],
            "education": education,
            "conferences": [
                *resume.conferences,
                Conference(
                    id=EntryId("conf-summit-2021"),
                    name="Widget Summit",
                    start_date="2021-05-01",
                    location="Lisbon",
                    role="speaker",
                ),
            ],
            "memberships": [
                *resume.memberships,
                Membership(
                    id=EntryId("member-ieee"),
                    organization="IEEE",
                    url="https://ieee.org",
                ),
            ],
            "quote": "Make it work, then make it right.",
            "certificates": [
                Certificate(
                    id=EntryId("cert-ml"),
                    name="Applied ML",
                    date="2020",
                    institution_id=EntryId("inst-testuni"),
                    format="Online",
                    url="https://example.com/cert",
                ),
            ],
            "leadership": [
                LeadershipCategory(
                    name="Mentoring",
                    items=[LeadershipItem(label="Team", description="Mentors five.")],
                ),
            ],
            "projects": [
                Project(
                    id=EntryId("proj-oss"),
                    name="Open Widget",
                    description="A library.",
                    url="https://example.com/oss",
                ),
            ],
            "book_reviews": [
                BookReview(
                    id=EntryId("review-widgets"),
                    title="Widgets in Action",
                    author="B. Author",
                    publisher="Press",
                    date="2019",
                ),
            ],
            "interests": [Interest(name="Climbing", description="Climbs.")],
        }
    )


def _with_presentation(semantics: SemanticOverlay) -> SemanticOverlay:
    presented = Relationship(
        source_id=EntryId("proj-widget"),
        target_id=EntryId("conf-summit-2021"),
        type=RelationshipType.presented_at,
    )
    return semantics.model_copy(
        update={"relationships": [*semantics.relationships, presented]}
    )


def _typst_sources(store: ResumeStore) -> dict[str, str]:
    every_section = TailoringSpec(
        job_title="Test Role",
        section_order=[
            SectionDirective(section_name=name, include=True, position=position)
            for position, name in enumerate(EVERY_SECTION)
        ],
    )
    return {
        "full": render_typst(store),
        "plain": render_typst(store, enrich=False),
        "tailored": render_tailored_typst(store, every_section),
    }


_NAMED_ARGUMENT = re.compile(r"^  ([a-z][a-z-]*):", re.MULTILINE)


def _named_arguments(source: str, function: str) -> list[set[str]]:
    """Named arguments of every multi-line ``function(...)`` call in *source*.

    The templates write one argument per line, indented two spaces, and close
    the call with a parenthesis in the first column. The first argument may
    share the opening line, so the match starts right after the parenthesis.
    """
    calls = re.findall(
        rf"^{re.escape(function)}\((.*?)^\)", source, re.MULTILINE | re.DOTALL
    )
    return [set(_NAMED_ARGUMENT.findall(call)) for call in calls]


def _entry_arguments(source: str) -> list[set[str]]:
    return [
        named
        for function in CV_ENTRY_FUNCTIONS
        for named in _named_arguments(source, function)
    ]


def _undeclared(calls: list[set[str]], declared: frozenset[str]) -> set[str]:
    return set().union(*calls) - declared


def _entries_missing(source: str, required: frozenset[str]) -> list[set[str]]:
    return [named for named in _entry_arguments(source) if not required <= named]


def _bullets_outside_the_right_column(source: str) -> list[str]:
    outside, in_right_column = [], False
    for line in source.splitlines():
        if line == RIGHT_COLUMN_OPEN:
            in_right_column = True
        elif line == RIGHT_COLUMN_CLOSE:
            in_right_column = False
        elif line.startswith("- ") and not in_right_column:
            outside.append(line)
    return outside
