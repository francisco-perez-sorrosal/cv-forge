"""A project under a role links to its own address in every full format."""

from __future__ import annotations

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.render.renderers import (
    render_html,
    render_latex,
    render_markdown,
    render_typst,
)

ADDRESS = "https://example.com/tool_box"


@pytest.fixture
def store(minimal_resume, minimal_semantics) -> ResumeStore:
    role = next(w for w in minimal_resume.work if w.projects)
    linked = role.projects[0].model_copy(update={"name": "Tool", "url": ADDRESS})
    work = [
        w.model_copy(update={"projects": [linked, *w.projects[1:]]}) if w is role else w
        for w in minimal_resume.work
    ]
    return ResumeStore(
        minimal_resume.model_copy(update={"work": work}), minimal_semantics
    )


@pytest.mark.parametrize(
    ("render", "link"),
    [
        (render_markdown, f"[Tool]({ADDRESS})"),
        (render_latex, "{Tool}"),
        (render_typst, f'#link("{ADDRESS}")[Tool]'),
        (render_html, f'href="{ADDRESS}"'),
    ],
    ids=["markdown", "latex", "typst", "html"],
)
def test_project_name_carries_its_address(store, render, link):
    printed = render(store)
    assert link in printed
    assert "example.com/tool" in printed
