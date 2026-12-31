"""The CV as a document: Markdown, LaTeX, HTML or Typst source.

Each function gives one format, in full or tailored to a job. Markdown can also
be asked for by section or by role, which is how an agent reads the CV.
"""

from __future__ import annotations

import re

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import WorkEntry
from cv_forge.models.tailoring import TailoringSpec
from cv_forge.render.context import (
    Context,
    role_context,
    tailored_context,
    template_context,
)
from cv_forge.render.environment import HTML, LATEX, MARKDOWN, TYPST
from cv_forge.render.html_context import html_page_context

# How the Markdown template marks where each of its sections begins and ends.
_SECTION = re.compile(
    r"<!-- SECTION: (.+?) -->\n(.*?)<!-- END_SECTION: \1 -->", re.DOTALL
)
_BLANK_LINES = re.compile(r"\n{3,}")


# --- Markdown ---


def render_markdown(store: ResumeStore, *, enrich: bool = True) -> str:
    return "\n\n".join(render_sections(store, enrich=enrich).values()) + "\n"


def render_sections(store: ResumeStore, *, enrich: bool = True) -> dict[str, str]:
    """Section name -> its Markdown, in the order they print, no empty ones."""
    context = template_context(store, enrich=enrich)
    return parse_sections(MARKDOWN.get_template("cv.md.j2").render(context))


def section_names(store: ResumeStore, *, enrich: bool = True) -> list[str]:
    return list(render_sections(store, enrich=enrich))


def get_section(store: ResumeStore, name: str, *, enrich: bool = True) -> str | None:
    """The section called *name*, whatever its capitals, blanks and '&'."""
    wanted = _plain(name)
    sections = render_sections(store, enrich=enrich).items()
    return next((text for key, text in sections if _plain(key) == wanted), None)


def render_work_entry(
    work: WorkEntry, store: ResumeStore, *, enrich: bool = True
) -> str:
    """One role with its projects."""
    context = role_context(work, store, enrich=enrich)
    return _without_gaps(MARKDOWN.get_template("_work_entry.md.j2").render(context))


def parse_sections(printed: str) -> dict[str, str]:
    """What the Markdown template printed, by section."""
    found = ((s[1].strip(), _without_gaps(s[2])) for s in _SECTION.finditer(printed))
    return {name: text for name, text in found if text}


def _without_gaps(text: str) -> str:
    return _BLANK_LINES.sub("\n\n", text).strip()


def _plain(name: str) -> str:
    return " ".join(name.lower().replace("&", "").split())


# --- HTML ---


def render_html(
    store: ResumeStore, *, enrich: bool = True, release_tag: str | None = None
) -> str:
    """The self-contained interactive page.

    `release_tag` is an input, never a clock: the same tag, or none, gives the
    same bytes. The page shows it in a `<meta name="cv-release-tag">` and in
    its footer, and a calendar-versioned tag also dates its structured data.
    """
    shared = template_context(store, enrich=enrich)
    page = html_page_context(store, shared, enrich=enrich, release_tag=release_tag)
    return _without_template_layout(
        HTML.get_template("cv.html.j2").render(shared | page)
    )


def _without_template_layout(page: str) -> str:
    """Drop what only the templates' authors read: indentation, blank lines
    and the empty `/**/` a template comment leaves in a style or a script.

    A line break still separates what it separated, so the page renders the
    same, some 7% lighter.
    """
    lines = (line.strip() for line in page.splitlines())
    return "\n".join(line for line in lines if line and line != "/**/") + "\n"


# --- LaTeX (moderncv) and Typst (moderner-cv) ---


def render_latex(store: ResumeStore) -> str:
    return _latex(template_context(store, enrich=False))


def render_tailored_latex(store: ResumeStore, spec: TailoringSpec) -> str:
    return _latex(tailored_context(store, spec))


def render_typst(store: ResumeStore, *, enrich: bool = True) -> str:
    return _typst(template_context(store, enrich=enrich))


def render_tailored_typst(store: ResumeStore, spec: TailoringSpec) -> str:
    return _typst(tailored_context(store, spec))


def _latex(context: Context) -> str:
    return LATEX.get_template("cv.tex.j2").render(context)


def _typst(context: Context) -> str:
    return TYPST.get_template("cv.typ.j2").render(context)
