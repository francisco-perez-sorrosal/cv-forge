"""The way to reach the candidate, when the data holds no address at all.

The email address is not published, so it need not be in the data. "Ask me"
must be there without it, and must lead to the profile a reader can write to.
"""

from __future__ import annotations

import pytest

from cv_forge.data.store import ResumeStore
from cv_forge.render.renderers import (
    render_html,
    render_latex,
    render_markdown,
    render_typst,
)

PROFILE = "https://linkedin.com/in/test"


@pytest.fixture
def store(minimal_resume, minimal_semantics) -> ResumeStore:
    info = minimal_resume.personal_info.model_copy(update={"email": "", "phone": ""})
    return ResumeStore(
        minimal_resume.model_copy(update={"personal_info": info}), minimal_semantics
    )


@pytest.mark.parametrize(
    "render", [render_html, render_latex, render_markdown, render_typst]
)
def test_ask_me_is_there_and_leads_to_the_profile(render, store):
    printed = render(store)
    assert "Ask me" in printed
    assert PROFILE in printed


def test_markdown_links_the_words_themselves(store):
    assert f"[Ask me]({PROFILE})" in render_markdown(store)


def test_typst_links_the_words_themselves(store):
    assert f'contact: ("envelope", "{PROFILE}", "Ask me")' in render_typst(store)
