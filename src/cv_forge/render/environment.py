"""What the templates are read with: one Jinja environment for each format.

A filter that words something differently in each format has one name in all of
them, such as `period`: a template asks for the thing, not for its format.
Nothing here depends on the CV, so a template is compiled once and then kept.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

from cv_forge.render import html_overview, html_text
from cv_forge.render.dates import (
    SOURCE_DASH,
    conference_period,
    html_period,
    markdown_period,
    source_period,
)
from cv_forge.render.escaping import (
    latex_escape,
    latex_url,
    typst_escape,
    typst_string,
)

TEMPLATES_DIR = Path(__file__).parent / "templates"


def _environment(
    *, autoescape: bool = False, **filters: Callable[..., Any]
) -> Environment:
    environment = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=autoescape,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    environment.filters |= filters
    return environment


def _without_final_period(text: str) -> str:
    """For items that are joined with semicolons."""
    return text.rstrip(".")


MARKDOWN = _environment(period=markdown_period, conf_period=conference_period)
HTML = _environment(
    autoescape=True,
    period=html_period,
    conf_period=conference_period,
    sentences=html_text.sentences,
    panel_label=html_text.panel_label,
    project_label=html_text.project_label,
    mark_figures=html_text.mark_figures,
    degree_name=html_overview.degree_name,
)
LATEX = _environment(
    period=source_period,
    conf_period=partial(conference_period, dash=SOURCE_DASH),
    strip_period=_without_final_period,
    latex_escape=latex_escape,
    latex_url=latex_url,
)
TYPST = _environment(
    period=source_period,
    conf_period=conference_period,
    strip_period=_without_final_period,
    typst_escape=typst_escape,
    typst_string=typst_string,
)
