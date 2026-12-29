"""A paper's title links to the paper in every full format."""

from __future__ import annotations

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.render.renderers import (
    render_html,
    render_latex,
    render_markdown,
    render_typst,
)

ADDRESS = "https://example.com/paper"


def _store(resume, semantics, url: str) -> ResumeStore:
    paper = resume.publications[0].model_copy(update={"name": "Paper", "url": url})
    return ResumeStore(resume.model_copy(update={"publications": [paper]}), semantics)


@pytest.mark.parametrize(
    ("render", "link"),
    [
        (render_markdown, f"*[Paper]({ADDRESS})*"),
        (render_latex, rf"\textit{{\href{{{ADDRESS}}}{{Paper}}}}"),
        (render_typst, f'_#link("{ADDRESS}")[Paper]_'),
        (
            render_html,
            f'<a href="{ADDRESS}" target="_blank" rel="noopener">Paper</a>',
        ),
    ],
    ids=["markdown", "latex", "typst", "html"],
)
def test_paper_title_carries_its_address(
    minimal_resume, minimal_semantics, render, link
):
    assert link in render(_store(minimal_resume, minimal_semantics, ADDRESS))


@pytest.mark.parametrize(
    ("render", "title"),
    [
        (render_markdown, "*Paper*"),
        (render_latex, r"\textit{Paper}"),
        (render_typst, "_Paper_"),
        (render_html, '<span class="publication-title">Paper</span>'),
    ],
    ids=["markdown", "latex", "typst", "html"],
)
def test_paper_without_an_address_prints_its_title_alone(
    minimal_resume, minimal_semantics, render, title
):
    assert title in render(_store(minimal_resume, minimal_semantics, ""))
