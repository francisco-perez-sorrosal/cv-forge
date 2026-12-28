"""Tests for Typst rendering: filters, full CV, and tailored CV."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import Profile, Resume
from cv_forge.models.semantics import SemanticOverlay
from cv_forge.models.tailoring import (
    EntryEmphasis,
    SectionDirective,
    TailoringSpec,
)
from cv_forge.render.escaping import typst_escape, typst_string
from cv_forge.render.renderers import (
    _typst_period_filter,
    render_tailored_typst,
    render_typst,
)
from tests.support.typeset import (
    HOSTILE_TEXT,
    every_section_spec,
    fields_not_printed_as_written,
    fields_on_the_page,
    fully_populated,
    unspaced,
    with_presentation,
    with_publications_of_any_year,
    with_text_in_every_field,
)

# --- Typst escape filter ---


class TestTypstEscapeFilter:
    def test_escapes_hash(self):
        assert typst_escape("#set") == "\\#set"

    def test_escapes_dollar(self):
        assert typst_escape("$x$") == "\\$x\\$"

    def test_escapes_at(self):
        assert typst_escape("@ref") == "\\@ref"

    def test_escapes_angle_brackets(self):
        assert typst_escape("<label>") == "\\<label\\>"

    def test_plain_text_unchanged(self):
        assert typst_escape("Hello world") == "Hello world"

    def test_mixed_special_chars(self):
        result = typst_escape("Use #func with $math and @cite")
        assert "\\#func" in result
        assert "\\$math" in result
        assert "\\@cite" in result

    def test_empty_string(self):
        assert typst_escape("") == ""

    @pytest.mark.parametrize(
        ("text", "escaped"),
        [
            pytest.param("a*b", r"a\*b", id="strong marker"),
            pytest.param("_x_", r"\_x\_", id="emphasis marker"),
            pytest.param("`x`", r"\`x\`", id="raw text"),
            pytest.param("~100", r"\~100", id="non-breaking space"),
            pytest.param("[x]", r"\[x\]", id="content block"),
            pytest.param("C:\\dir", r"C:\\dir", id="backslash"),
            pytest.param("a // b", r"a \// b", id="line comment"),
            pytest.param("a /* b", r"a \/\* b", id="block comment"),
            pytest.param("a */ b", r"a \*/ b", id="end of block comment"),
            pytest.param("a-?b", r"a\-?b", id="soft hyphen"),
        ],
    )
    def test_escapes_markup_syntax(self, text, escaped):
        assert typst_escape(text) == escaped

    @pytest.mark.parametrize(
        ("text", "escaped"),
        [
            pytest.param("I/O/", r"I/O\/", id="last character"),
            pytest.param("/usr/bin", r"\/usr/bin", id="first character"),
        ],
    )
    def test_escapes_a_slash_the_template_could_turn_into_a_comment(
        self, text, escaped
    ):
        # `*I/O/*:` would open a block comment and `*/usr/bin*:` close one.
        assert typst_escape(text) == escaped

    @pytest.mark.parametrize(
        ("text", "escaped"),
        [
            pytest.param("= x", r"\= x", id="heading"),
            pytest.param("== x", r"\== x", id="subheading"),
            pytest.param("- x", r"\- x", id="bullet"),
            pytest.param("+ x", r"\+ x", id="numbered item"),
            pytest.param("/ x: y", r"\/ x: y", id="term"),
            pytest.param("12. x", r"12\. x", id="explicit number"),
            pytest.param("-", r"\-", id="marker alone"),
            pytest.param("  - x", r"  \- x", id="indented"),
            pytest.param("a\n- b", "a\n\\- b", id="second line"),
        ],
    )
    def test_escapes_a_marker_that_starts_a_line(self, text, escaped):
        assert typst_escape(text) == escaped

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param("a - b = c + d / e", id="markers inside a line"),
            pytest.param("CI/CD, I/O and 3.5", id="slashes and decimals"),
            pytest.param('it\'s "quoted" -- and so on...', id="typography"),
            pytest.param("ratio 1:2 (50%) & more!", id="plain punctuation"),
        ],
    )
    def test_leaves_text_typst_prints_as_written_or_typesets_on_purpose(self, text):
        assert typst_escape(text) == text

    @pytest.mark.parametrize(
        ("text", "escaped"),
        [
            pytest.param(
                "https://example.com/a_b~c#d",
                '#link("https://example.com/a_b~c#d");',
                id="whole value",
            ),
            pytest.param(
                "See https://example.com/a_b.",
                'See #link("https://example.com/a_b");.',
                id="before a full stop",
            ),
            pytest.param(
                "(http://example.com/a(b)c)",
                '(#link("http://example.com/a(b)c");)',
                id="in parentheses",
            ),
        ],
    )
    def test_writes_a_url_as_an_explicit_link(self, text, escaped):
        assert typst_escape(text) == escaped

    def test_url_with_an_unclosed_bracket_is_plain_text(self):
        # Typst refuses such a URL as an automatic link.
        assert typst_escape("https://a.b/[c") == r"https:\//a.b/\[c"


class TestTypstStringFilter:
    @pytest.mark.parametrize(
        ("text", "escaped"),
        [
            pytest.param('a"b', r"a\"b", id="quote"),
            pytest.param("a\\b", r"a\\b", id="backslash"),
            pytest.param('\\"', r"\\\"", id="backslash before a quote"),
            pytest.param(
                "https://example.com/a_b#c", "https://example.com/a_b#c", id="url"
            ),
        ],
    )
    def test_keeps_a_value_inside_its_string_literal(self, text, escaped):
        assert typst_string(text) == escaped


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

# Reads back what a compiled document prints. Every text element reports its
# string and every smart quote the straight character it was typed as, so the
# result is the text of the page in document order, header and footer included.
PRINTED_TEXT_PROBE = """\
#show text: it => it + [#metadata(it.text)<printed>]
#show smartquote: it => it + [#metadata(if it.double { "\\"" } else { "'" })<printed>]
#include "cv.typ"
"""
PRINTED_TEXT = "query(<printed>).map(piece => piece.value).join()"
LINK_TARGETS = "query(link).map(link => link.dest)"

# Where the templates put a value: at the start of a line, of a list item, of a
# heading or of a content block, inside emphasis, and right before the markup
# and punctuation they add after it.
PLACEMENTS = (
    "{}",
    "- {}",
    "== {}",
    "#box[{}]",
    "#box[{}.]",
    "_{}_, 2021",
    "*{}*: text",
    "(In {} 2019)",
)
NEXT_PLACEMENT = "NEXTPLACEMENT"

# One field each from the header, the quote under it, the first and the last
# section; the name is also the only text in the footer.
FIELDS_ACROSS_THE_PAGE = {
    "personal_info.name",
    "personal_info.label",
    "quote",
    "interests[0].description",
}

TEXT_TYPST_WOULD_READ_AS_MARKUP = (
    "50% of *all* users",
    "snake_case and _emphasis_",
    "run `make` twice",
    "~100 ms",
    "see [1] and ]",
    "an open [ bracket",
    "C:\\dir\\new and a trailing \\",
    "\\u{41} is not A",
    "price $5 or $x^2$",
    "#import and #set text(red)",
    "user@example.com and @ref",
    "a <label> and x<y",
    "before // after",
    "before /* inside */ after",
    "stray */ end",
    "I/O/",
    "/usr/local/bin",
    "soft-?hyphen",
    "= not a heading",
    "== not a subheading",
    "- not a bullet",
    "+ not a numbered item",
    "/ not a term: at all",
    "1. not a list",
    "first line\n- second line\n= third line\n+ fourth\n/ fifth: line\n2. sixth",
    "see https://example.com/a_b~c?d=e&f#g",
    "(https://example.com/a(b)c) and http://example.org.",
    "https://example.com/[unclosed",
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
                    Profile(
                        network="LinkedIn",
                        username="octo-in",
                        url="https://linkedin.com/in/octo-in",
                    ),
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


class TestHeaderIcons:
    def test_icons_are_drawn_where_no_icon_font_is_installed(
        self, minimal_resume, minimal_semantics, tmp_path, typst_package_cache
    ):
        # The compiler ignores system fonts here, as on a machine without Font
        # Awesome, where an icon left as a character prints an empty box.
        personal_info = minimal_resume.personal_info.model_copy(
            update={
                "url": "https://example.com/",
                "profiles": [
                    Profile(network="GitHub", username="octo"),
                    Profile(
                        network="LinkedIn",
                        username="octo-in",
                        url="https://linkedin.com/in/octo-in",
                    ),
                ],
            }
        )
        resume = minimal_resume.model_copy(update={"personal_info": personal_info})
        source = tmp_path / "cv.typ"
        source.write_text(render_typst(ResumeStore(resume, minimal_semantics)))

        result = _run_typst(
            "compile",
            [str(source), str(tmp_path / "page-{p}.svg")],
            tmp_path,
            typst_package_cache,
        )

        assert result.returncode == 0, result.stderr
        first_page = (tmp_path / "page-1.svg").read_text(encoding="utf-8")
        contact_github_linkedin_homepage = 4
        assert first_page.count("<image") == contact_github_linkedin_homepage


class TestCallContractOnFullyPopulatedData(CallContract):
    """Fills the optional sections and fields the minimal fixture leaves empty."""

    @pytest.fixture(params=RENDER_VARIANTS)
    def source(self, request, minimal_resume, minimal_semantics) -> str:
        store = ResumeStore(
            fully_populated(minimal_resume), with_presentation(minimal_semantics)
        )
        return _typst_sources(store)[request.param]


class TestCallContractOnHostileText(CallContract):
    """Every free-text field holds the characters Typst reads as syntax."""

    @pytest.fixture(params=RENDER_VARIANTS)
    def variant(self, request) -> str:
        return request.param

    @pytest.fixture
    def source(self, variant, minimal_resume, minimal_semantics) -> str:
        sources, _ = _typst_sources_holding(
            HOSTILE_TEXT, minimal_resume, minimal_semantics
        )
        return sources[variant]

    def test_every_field_on_the_page_reads_as_written(
        self, variant, minimal_resume, minimal_semantics, tmp_path, typst_package_cache
    ):
        hostile, values = _typst_sources_holding(
            HOSTILE_TEXT, minimal_resume, minimal_semantics
        )
        plain, _ = _typst_sources_holding("", minimal_resume, minimal_semantics)

        printed = _printed_text(hostile[variant], tmp_path, typst_package_cache)
        printed_plain = _printed_text(plain[variant], tmp_path, typst_package_cache)

        assert fields_not_printed_as_written(printed, printed_plain, values) == []

    def test_header_body_and_footer_text_can_all_be_read_back(
        self, variant, minimal_resume, minimal_semantics, tmp_path, typst_package_cache
    ):
        # Guards the check above: it only covers fields it can see on the page.
        plain, values = _typst_sources_holding("", minimal_resume, minimal_semantics)

        printed_plain = _printed_text(plain[variant], tmp_path, typst_package_cache)

        assert FIELDS_ACROSS_THE_PAGE <= set(fields_on_the_page(printed_plain, values))

    def test_section_name_cannot_break_out_of_its_comment(self, minimal_store):
        spec = TailoringSpec(
            job_title="Test Role",
            section_order=[
                SectionDirective(
                    section_name='Skills\n#panic("injected")', include=True, position=0
                ),
            ],
        )
        source = render_tailored_typst(minimal_store, spec)
        assert re.findall(r"^#panic", source, re.MULTILINE | re.IGNORECASE) == []


class TestEscapedTextInTypstMarkup:
    @pytest.mark.parametrize("text", TEXT_TYPST_WOULD_READ_AS_MARKUP)
    def test_text_is_printed_as_written_wherever_a_template_puts_it(
        self, text, tmp_path, typst_package_cache
    ):
        document = _in_every_placement(typst_escape(text))

        printed = _printed_text(document, tmp_path, typst_package_cache)

        assert _placements_not_printing(text, printed) == []

    @pytest.mark.parametrize(
        ("text", "targets"),
        [
            pytest.param(
                "See https://example.com/a_b~c?d=e&f#g",
                ["https://example.com/a_b~c?d=e&f#g"],
                id="end of the value",
            ),
            pytest.param(
                "(https://example.com/a(b)c) or http://example.org.",
                ["https://example.com/a(b)c", "http://example.org"],
                id="closing punctuation stays outside",
            ),
        ],
    )
    def test_url_in_text_stays_a_link(
        self, text, targets, tmp_path, typst_package_cache
    ):
        document = f"_{typst_escape(text)}_"

        linked = _typst_eval(document, LINK_TARGETS, tmp_path, typst_package_cache)

        assert linked == targets


class TestPublicationList:
    @pytest.fixture(params=RENDER_VARIANTS)
    def source(self, request, minimal_resume, minimal_semantics) -> str:
        store = ResumeStore(
            with_publications_of_any_year(minimal_resume), minimal_semantics
        )
        return _typst_sources(store)[request.param]

    def test_lists_every_publication_newest_first_whatever_its_year(self, source):
        assert _publications_listed(source) == [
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
        source = render_typst(ResumeStore(industry_only, minimal_semantics))
        assert _publications_listed(source) == ["Deep NLP for Widgets"]


@pytest.mark.integration
class TestCallContractOnRealData(CallContract):
    @pytest.fixture(params=RENDER_VARIANTS)
    def source(self, request, real_store) -> str:
        return _typst_sources(real_store)[request.param]

    def test_lists_every_publication_in_the_data(self, source, real_store):
        assert len(_publications_listed(source)) == len(real_store.resume.publications)


@pytest.fixture
def typst_package_cache(request) -> Path:
    """Downloaded Typst packages, kept in the pytest cache between local runs."""
    return request.config.cache.mkdir("typst-packages")


def _compile_typst(
    source: str, workdir: Path, package_cache: Path
) -> subprocess.CompletedProcess[str]:
    document = workdir / "cv.typ"
    document.write_text(source, encoding="utf-8")
    return _run_typst(
        "compile", [str(document), str(workdir / "cv.pdf")], workdir, package_cache
    )


def _printed_text(source: str, workdir: Path, package_cache: Path) -> str:
    """The text *source* prints once compiled, in document order."""
    return _typst_eval(source, PRINTED_TEXT, workdir, package_cache)


def _typst_eval(
    source: str, expression: str, workdir: Path, package_cache: Path
) -> object:
    """Evaluate *expression* against the compiled *source*, read through the probe."""
    (workdir / "cv.typ").write_text(source, encoding="utf-8")
    probe = workdir / "probe.typ"
    probe.write_text(PRINTED_TEXT_PROBE, encoding="utf-8")
    result = _run_typst("eval", [f"--in={probe}", expression], workdir, package_cache)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _run_typst(
    subcommand: str, arguments: list[str], workdir: Path, package_cache: Path
) -> subprocess.CompletedProcess[str]:
    """Run the compiler the way a bare CI runner would.

    System fonts and locally installed packages are ignored, so the outcome does
    not depend on the machine. The first run on an empty *package_cache* needs
    the network and fails without it: this check never skips.
    """
    command = [
        "typst",
        subcommand,
        "--ignore-system-fonts",
        f"--package-path={workdir / 'local-packages'}",
        f"--package-cache-path={package_cache}",
        *arguments,
    ]
    return subprocess.run(
        command, capture_output=True, text=True, timeout=TYPST_TIMEOUT_SECONDS
    )


def _typst_sources_holding(
    text: str, resume: Resume, semantics: SemanticOverlay
) -> tuple[dict[str, str], dict[str, str]]:
    """Every render of a fully populated resume whose free-text fields hold *text*.

    Returns the renders by variant and the value each field received.
    """
    filled, spec, values = with_text_in_every_field(fully_populated(resume), text)
    store = ResumeStore(filled, with_presentation(semantics))
    return _typst_sources(store, spec), values


def _in_every_placement(escaped: str) -> str:
    paragraphs = [placement.format(escaped) for placement in PLACEMENTS]
    return f"\n\n{NEXT_PLACEMENT}\n\n".join(paragraphs)


def _placements_not_printing(text: str, printed: str) -> list[str]:
    pieces = unspaced(printed).split(NEXT_PLACEMENT)
    return [
        placement
        for placement, piece in zip(PLACEMENTS, pieces, strict=True)
        if unspaced(text) not in piece
    ]


def _publications_listed(source: str) -> list[str]:
    return re.findall(r"^- _(.+)_\. In ", source, re.MULTILINE)


def _typst_sources(
    store: ResumeStore, spec: TailoringSpec | None = None
) -> dict[str, str]:
    return {
        "full": render_typst(store),
        "plain": render_typst(store, enrich=False),
        "tailored": render_tailored_typst(store, spec or every_section_spec()),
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
