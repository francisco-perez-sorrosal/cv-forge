"""Tests for LaTeX rendering: escaping, the document header and publications."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import Location, Resume
from cv_forge.models.semantics import SemanticOverlay
from cv_forge.models.tailoring import SectionDirective, TailoringSpec
from cv_forge.render.escaping import latex_escape, latex_url
from cv_forge.render.renderers import render_latex, render_tailored_latex
from tests.support.typeset import (
    HOSTILE_TEXT,
    every_section_spec,
    fields_not_printed_as_written,
    fields_on_the_page,
    fully_populated,
    lines_left_as_typed,
    with_presentation,
    with_publications_of_any_year,
    with_text_in_every_field,
)

LATEX_VARIANTS = ("full", "tailored")

# Bounds a compile that stops to ask for input.
LATEX_TIMEOUT_SECONDS = 120

# The curly quotes LaTeX typesets for an apostrophe and a backtick, mapped back
# to the characters that were typed.
TYPED_QUOTES = str.maketrans({"’": "'", "‘": "`"})

# pdftotext drops whatever falls outside the sheet, and a header line that
# holds the whole hostile text is wider than A4. A larger sheet around the
# same text block keeps every line where it can be read.
BEGIN_DOCUMENT = r"\begin{document}"
OVERSIZED_SHEET = r"\geometry{papersize={400cm,400cm}}"

# One field each from the header, the quote under it, the first and the last
# section.
FIELDS_ACROSS_THE_PAGE = {
    "personal_info.name",
    "personal_info.label",
    "quote",
    "interests[0].description",
}

SAN_FRANCISCO = Location(
    city="San Francisco", region="CA", country_code="US", postal_code="94123"
)


# --- LaTeX escape filters ---


class TestLatexEscapeFilter:
    @pytest.mark.parametrize(
        ("text", "escaped"),
        [
            pytest.param("a\\b", r"a\textbackslash{}b", id="backslash"),
            pytest.param("{x}", r"\{x\}", id="braces"),
            pytest.param("$5", r"\$5", id="dollar"),
            pytest.param("R&D", r"R\&D", id="ampersand"),
            pytest.param("C#", r"C\#", id="hash"),
            pytest.param("50%", r"50\%", id="percent"),
            pytest.param("a_b", r"a\_b", id="underscore"),
            pytest.param("~100", r"\textasciitilde{}100", id="tilde"),
            pytest.param("x^2", r"x\textasciicircum{}2", id="caret"),
            pytest.param("[x]", "{[}x{]}", id="brackets"),
        ],
    )
    def test_prints_a_character_latex_reads_as_syntax(self, text, escaped):
        assert latex_escape(text) == escaped

    @pytest.mark.parametrize(
        ("text", "escaped"),
        [
            pytest.param("\\{", r"\textbackslash{}\{", id="backslash then brace"),
            pytest.param("\\\\", r"\textbackslash{}\textbackslash{}", id="line break"),
            pytest.param("~^", r"\textasciitilde{}\textasciicircum{}", id="accents"),
            pytest.param("\\&", r"\textbackslash{}\&", id="escaped ampersand"),
        ],
    )
    def test_never_escapes_its_own_replacements(self, text, escaped):
        assert latex_escape(text) == escaped

    @pytest.mark.parametrize(
        "text",
        [
            pytest.param("Hello world", id="plain text"),
            pytest.param("it's ``quoted'' -- and `so` on...", id="typography"),
            pytest.param("CI/CD: a < b > c | d (x; y), z = 1 + 2!", id="punctuation"),
        ],
    )
    def test_leaves_text_latex_prints_as_written_or_typesets_on_purpose(self, text):
        assert latex_escape(text) == text


class TestLatexUrlFilter:
    @pytest.mark.parametrize(
        ("url", "escaped"),
        [
            pytest.param("a%20b", r"a\%20b", id="percent"),
            pytest.param("a#b", r"a\#b", id="fragment"),
            pytest.param("a&b", r"a\&b", id="ampersand"),
            pytest.param("a\\b", r"a\%5Cb", id="backslash"),
            pytest.param("{x}", r"\%7Bx\%7D", id="braces"),
            pytest.param("a^b", r"a\%5Eb", id="caret"),
        ],
    )
    def test_keeps_a_link_target_intact(self, url, escaped):
        assert latex_url(url) == escaped

    def test_leaves_the_characters_a_link_target_may_hold(self):
        url = "https://example.com/a_b~c?d=e$f"
        assert latex_url(url) == url


# --- Free text in the rendered source ---


class TestHostileTextInTheSource:
    """Every free-text field holds the characters LaTeX reads as syntax."""

    @pytest.fixture(params=LATEX_VARIANTS)
    def source(self, request, minimal_resume, minimal_semantics) -> str:
        sources, _ = _latex_sources_holding(
            HOSTILE_TEXT, minimal_resume, minimal_semantics
        )
        return sources[request.param]

    def test_no_field_reaches_the_source_as_typed(self, source):
        assert lines_left_as_typed(source, HOSTILE_TEXT) == []

    def test_section_name_cannot_break_out_of_its_comment(self, minimal_store):
        spec = TailoringSpec(
            job_title="Test Role",
            section_order=[
                SectionDirective(
                    section_name="Skills\n\\input{secret}", include=True, position=0
                ),
            ],
        )
        source = render_tailored_latex(minimal_store, spec)
        assert _lines_starting_with(r"\input{secret}", source.lower()) == []


@pytest.mark.integration
class TestHostileTextInTheCompiledPdf:
    """Compiles with latexmk and reads the PDF back with pdftotext.

    CI has neither tool. The marker keeps these tests out of the CI run, and
    where they are selected a missing tool fails them: they never pass without
    compiling.
    """

    @pytest.fixture(params=LATEX_VARIANTS)
    def variant(self, request) -> str:
        return request.param

    def test_every_field_on_the_page_reads_as_written(
        self, variant, minimal_resume, minimal_semantics, tmp_path
    ):
        hostile, values = _latex_sources_holding(
            HOSTILE_TEXT, minimal_resume, minimal_semantics
        )
        plain, _ = _latex_sources_holding("", minimal_resume, minimal_semantics)

        printed = _printed_text(hostile[variant], tmp_path / "hostile")
        printed_plain = _printed_text(plain[variant], tmp_path / "plain")

        assert fields_not_printed_as_written(printed, printed_plain, values) == []

    def test_header_and_body_text_can_all_be_read_back(
        self, variant, minimal_resume, minimal_semantics, tmp_path
    ):
        # Guards the check above: it only covers fields it can see on the page.
        plain, values = _latex_sources_holding("", minimal_resume, minimal_semantics)

        printed_plain = _printed_text(plain[variant], tmp_path)

        assert FIELDS_ACROSS_THE_PAGE <= set(fields_on_the_page(printed_plain, values))


# --- Document header ---


class TestDocumentHeader:
    @pytest.mark.parametrize(
        ("location", "address"),
        [
            pytest.param(
                SAN_FRANCISCO,
                r"\address{94123 San Francisco, CA (US)}",
                id="no street",
            ),
            pytest.param(
                SAN_FRANCISCO.model_copy(update={"address": "1 Main St"}),
                r"\address{1 Main St}{94123 San Francisco, CA (US)}",
                id="street on its own line",
            ),
            pytest.param(Location(city="Madrid"), r"\address{Madrid}", id="city only"),
            pytest.param(Location(country_code="ES"), r"\address{ES}", id="country"),
        ],
    )
    def test_address_prints_the_lines_the_data_has(
        self, location, address, minimal_resume, minimal_semantics
    ):
        source = _latex_with_personal_info(
            minimal_resume, minimal_semantics, location=location
        )
        assert _lines_starting_with(r"\address", source) == [address]

    def test_no_address_line_without_a_location(self, minimal_store):
        assert _lines_starting_with(r"\address", render_latex(minimal_store)) == []

    @pytest.mark.parametrize(
        "url", ["https://example.com/", "http://example.com/", "example.com"]
    )
    def test_homepage_line_leaves_the_scheme_to_moderncv(
        self, url, minimal_resume, minimal_semantics
    ):
        # moderncv links the homepage to "https://" followed by its argument,
        # so a scheme in the argument gives a link to "https://http://...".
        source = _latex_with_personal_info(minimal_resume, minimal_semantics, url=url)
        assert _lines_starting_with(r"\homepage", source) == [r"\homepage{example.com}"]

    def test_no_homepage_line_without_a_url(self, minimal_store):
        assert _lines_starting_with(r"\homepage", render_latex(minimal_store)) == []

    def test_profile_without_username_is_left_out(self, minimal_store):
        # The fixture profiles carry a URL only; an empty handle would print
        # an icon with no text.
        assert _lines_starting_with(r"\social", render_latex(minimal_store)) == []

    def test_name_is_printed_whole(self, minimal_resume, minimal_semantics):
        source = _latex_with_personal_info(
            minimal_resume, minimal_semantics, name="Ana Maria Lopez"
        )
        assert _lines_starting_with(r"\name", source) == [
            r"\name{\Huge Ana}{\Huge Maria Lopez}"
        ]

    def test_ask_me_stands_in_for_the_email_address(self, minimal_store):
        assert _lines_starting_with(r"\email", render_latex(minimal_store)) == [
            r"\email{Ask me}"
        ]

    def test_ask_me_links_to_the_profile_and_not_to_an_address(self, minimal_store):
        source = render_latex(minimal_store)
        assert _lines_starting_with(r"\renewcommand*{\emaillink}", source) == [
            r"\renewcommand*{\emaillink}[2][]{\href{https://linkedin.com/in/test}{#2}}"
        ]

    def test_header_has_no_phone_line(self, minimal_store):
        assert _lines_starting_with(r"\phone", render_latex(minimal_store)) == []

    def test_no_contact_line_without_a_profile_to_write_to(
        self, minimal_resume, minimal_semantics
    ):
        source = _latex_with_personal_info(
            minimal_resume, minimal_semantics, profiles=[]
        )
        assert _lines_starting_with(r"\email", source) == []

    @pytest.mark.parametrize("variant", LATEX_VARIANTS)
    def test_email_address_stays_out_of_the_document(self, variant, minimal_store):
        assert "test@example.com" not in _latex_sources(minimal_store)[variant]


# --- Publications ---


class TestPublicationList:
    @pytest.fixture(params=LATEX_VARIANTS)
    def source(self, request, minimal_resume, minimal_semantics) -> str:
        store = ResumeStore(
            with_publications_of_any_year(minimal_resume), minimal_semantics
        )
        return _latex_sources(store)[request.param]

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
        source = render_latex(ResumeStore(industry_only, minimal_semantics))
        assert _publications_listed(source) == ["Deep NLP for Widgets"]


@pytest.mark.integration
class TestRealData:
    @pytest.fixture(params=LATEX_VARIANTS)
    def source(self, request, real_store) -> str:
        return _latex_sources(real_store)[request.param]

    def test_lists_every_publication_in_the_data(self, source, real_store):
        assert len(_publications_listed(source)) == len(real_store.resume.publications)


def _latex_sources(
    store: ResumeStore, spec: TailoringSpec | None = None
) -> dict[str, str]:
    return {
        "full": render_latex(store),
        "tailored": render_tailored_latex(store, spec or every_section_spec()),
    }


def _latex_sources_holding(
    text: str, resume: Resume, semantics: SemanticOverlay
) -> tuple[dict[str, str], dict[str, str]]:
    """Both renders of a fully populated resume whose free-text fields hold *text*.

    Returns the renders by variant and the value each field received.
    """
    filled, spec, values = with_text_in_every_field(fully_populated(resume), text)
    store = ResumeStore(filled, with_presentation(semantics))
    return _latex_sources(store, spec), values


def _latex_with_personal_info(
    resume: Resume, semantics: SemanticOverlay, **changes: object
) -> str:
    personal_info = resume.personal_info.model_copy(update=changes)
    changed = resume.model_copy(update={"personal_info": personal_info})
    return render_latex(ResumeStore(changed, semantics))


def _lines_starting_with(prefix: str, source: str) -> list[str]:
    return [line for line in source.splitlines() if line.startswith(prefix)]


def _publications_listed(source: str) -> list[str]:
    return re.findall(r"^\\item \\textit\{(.+)\}\. In ", source, re.MULTILINE)


def _printed_text(source: str, workdir: Path) -> str:
    """The text of *source* compiled the way `cv-forge render -f pdf` compiles it.

    The curly quotes LaTeX typesets for an apostrophe and a backtick are read
    back as the characters that were typed; every other character must come
    back as itself.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    document = workdir / "cv.tex"
    document.write_text(
        source.replace(BEGIN_DOCUMENT, f"{OVERSIZED_SHEET}\n{BEGIN_DOCUMENT}", 1),
        encoding="utf-8",
    )
    compiled = _run_in(
        workdir,
        "latexmk",
        "-pdf",
        "-interaction=nonstopmode",
        f"-output-directory={workdir}",
        str(document),
    )
    assert compiled.returncode == 0, compiled.stdout[-3000:]
    extracted = _run_in(
        workdir, "pdftotext", "-raw", "-enc", "UTF-8", str(workdir / "cv.pdf"), "-"
    )
    assert extracted.returncode == 0, extracted.stderr
    return extracted.stdout.translate(TYPED_QUOTES)


def _run_in(workdir: Path, *command: str) -> subprocess.CompletedProcess[str]:
    """Run *command* with *workdir* as its home, away from the developer's own."""
    return subprocess.run(
        command,
        cwd=workdir,
        env={**os.environ, "HOME": str(workdir)},
        capture_output=True,
        text=True,
        timeout=LATEX_TIMEOUT_SECONDS,
    )
