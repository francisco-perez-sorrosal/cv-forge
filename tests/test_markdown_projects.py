"""Markdown keeps both what a project was for and what was done."""

from __future__ import annotations

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.render.renderers import render_markdown


def _rendered_project(resume, semantics, **fields: str) -> str:
    role = next(w for w in resume.work if w.projects)
    changed = role.model_copy(
        update={"projects": [role.projects[0].model_copy(update=fields)]}
    )
    work = [changed if w is role else w for w in resume.work]
    return render_markdown(
        ResumeStore(resume.model_copy(update={"work": work}), semantics)
    )


@pytest.mark.parametrize(
    ("label", "description"),
    [("", "\nBuilt it.\n"), ("Approach", "**Approach**: Built it.")],
    ids=["plain", "labelled"],
)
def test_goal_does_not_hide_the_description(
    minimal_resume, minimal_semantics, label, description
):
    printed = _rendered_project(
        minimal_resume,
        minimal_semantics,
        goal="Make it fast.",
        description="Built it.",
        description_label=label,
    )

    assert "**Goal**: Make it fast." in printed
    assert description in printed
