"""The two-page CV as LaTeX source: the same content the Typst layout prints.

Unlike `cv.typ`, which reads the content as JSON, a LaTeX file holds its text,
so every value goes through `latex_escape` in the template (`tex`, `tex_url`).
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from cv_forge.render.escaping import latex_escape, latex_url

FONTS = "fonts/"


def two_page_latex(
    content: Mapping[str, object], scale: float, *, pages: int, fonts: str = FONTS
) -> str:
    """The source of the CV at *scale*, with *pages* as the total in its footer.

    *fonts* is the directory of the font files, ending in a slash.
    """
    template = _environment().get_template("cv.tex.j2")
    return template.render(**content, scale=scale, pages=pages, fonts=fonts)


@cache
def _environment() -> Environment:
    # Delimiters LaTeX never writes, so the template needs no raw blocks.
    env = Environment(
        loader=FileSystemLoader(Path(__file__).parent),
        undefined=StrictUndefined,
        block_start_string="((*",
        block_end_string="*))",
        variable_start_string="(((",
        variable_end_string=")))",
        comment_start_string="((#",
        comment_end_string="#))",
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    env.filters["tex"] = lambda value: latex_escape(str(value))
    env.filters["tex_url"] = latex_url
    return env
