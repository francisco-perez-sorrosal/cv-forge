"""One order of sections, in every format.

The web page, the LaTeX source of the PDF, the Typst source and the Markdown
print the sections of the CV in the order `cv_forge.render.sections` gives,
and nothing else decides it. A CV tailored to a job is the exception: its spec
names the sections and their order.
"""

from __future__ import annotations

import re

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.render.renderers import (
    render_html,
    render_latex,
    render_tailored_latex,
    render_tailored_typst,
    render_typst,
    section_names,
)
from cv_forge.render.sections import SECTION_KEYS, SECTION_NAMES
from tests.support.html_page import entries, parse_page
from tests.support.html_page_data import with_every_section
from tests.support.typeset import EVERY_SECTION, every_section_spec

# The order a technical CV in AI and software engineering is read in. Stated
# here in full, so a change to the order is a change someone made on purpose.
ORDER = (
    ("profile", "Profile and Goals"),
    ("experience", "Professional Experience"),
    ("research", "Academic Research Experience"),
    ("patents", "Patents"),
    ("skills", "Skills"),
    ("education", "Education"),
    ("courses", "Courses and Certifications"),
    ("leadership", "Leadership & Communication"),
    ("activities", "Other Activities Related to CS"),
    ("languages", "Languages"),
    ("interests", "Hobbies and Interests"),
)

# Where a typeset format titles a section in other words than its name.
TYPESET_TITLES = {
    "Courses": "Courses and Certifications",
    "Other Activities Related to Computer Science": "Other Activities Related to CS",
}

# Parts of the Markdown that come before the sections and are not among them.
MARKDOWN_PREAMBLE = ("header", "quote")


def named(titles: list[str]) -> list[str]:
    """Section names for the titles a typeset format printed, escapes undone."""
    plain = [title.replace("\\&", "&") for title in titles]
    return [TYPESET_TITLES.get(title, title) for title in plain]


def latex_sections(source: str) -> list[str]:
    return named(re.findall(r"^\\section\{(.+?)\}", source, flags=re.MULTILINE))


def typst_sections(source: str) -> list[str]:
    return named(re.findall(r"^= (.+)$", source, flags=re.MULTILINE))


def markdown_sections(store: ResumeStore) -> list[str]:
    return [name for name in section_names(store) if name not in MARKDOWN_PREAMBLE]


def page_sections(store: ResumeStore) -> list[str]:
    tiles = entries(parse_page(render_html(store)), level=1)
    return [tile.attributes["id"] for tile in tiles]


@pytest.fixture
def store(minimal_resume, minimal_semantics) -> ResumeStore:
    """A CV with something in every section."""
    return ResumeStore(with_every_section(minimal_resume), minimal_semantics)


class TestOneOrder:
    def test_order_is_the_one_stated_here(self):
        assert tuple(zip(SECTION_KEYS, SECTION_NAMES, strict=True)) == ORDER

    def test_web_page_follows_it(self, store):
        assert page_sections(store) == list(SECTION_KEYS)

    def test_markdown_follows_it(self, store):
        assert markdown_sections(store) == list(SECTION_NAMES)

    def test_latex_follows_it(self, store):
        assert latex_sections(render_latex(store)) == list(SECTION_NAMES)

    def test_typst_follows_it(self, store):
        assert typst_sections(render_typst(store)) == list(SECTION_NAMES)


class TestTailoredOrder:
    """A spec asks for every section in an order that is not the full CV's."""

    def test_spec_asks_for_another_order(self):
        assert sorted(EVERY_SECTION) == sorted(SECTION_NAMES)
        assert EVERY_SECTION != SECTION_NAMES

    def test_tailored_latex_follows_its_spec(self, store):
        tailored = render_tailored_latex(store, every_section_spec())
        assert latex_sections(tailored) == list(EVERY_SECTION)

    def test_tailored_typst_follows_its_spec(self, store):
        tailored = render_tailored_typst(store, every_section_spec())
        assert typst_sections(tailored) == list(EVERY_SECTION)
