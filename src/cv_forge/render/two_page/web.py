"""The two-page CV as a web page, from the same content the PDF prints."""

from __future__ import annotations

from collections.abc import Mapping
from functools import cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined


def two_page_html(
    content: Mapping[str, object], *, pdf_name: str, build: str, listed: bool
) -> str:
    """The page, which expects its PDF beside it and its fonts in `fonts/`.

    *build* names this version in the page, for a check that it is the one
    being served. Search engines are asked to leave out a page not *listed*.
    """
    template = _environment().get_template("page.html.j2")
    return template.render(**content, pdf_name=pdf_name, build=build, listed=listed)


@cache
def _environment() -> Environment:
    return Environment(
        loader=FileSystemLoader(Path(__file__).parent),
        undefined=StrictUndefined,
        autoescape=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )
