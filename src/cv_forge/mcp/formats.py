"""The formats the CV is offered in, each with the templates that make it."""

from __future__ import annotations

from dataclasses import dataclass

from cv_forge.render.environment import TEMPLATES_DIR


@dataclass(frozen=True, slots=True)
class Format:
    description: str
    files: tuple[str, ...]
    sections: bool = False
    enrichment: bool = False
    summarization: bool = False

    @property
    def capabilities(self) -> dict[str, bool]:
        return {
            "sections": self.sections,
            "enrichment": self.enrichment,
            "summarization": self.summarization,
        }

    def templates(self) -> list[dict[str, str]]:
        """The source of each template. A partial's name starts with '_'."""
        return [
            {
                "name": name,
                "role": "partial" if name.startswith("_") else "main",
                "source": (TEMPLATES_DIR / name).read_text(encoding="utf-8"),
            }
            for name in self.files
        ]


_LATEX_FILES = ("cv.tex.j2", "_preamble.tex.j2", "_work_entry.tex.j2")
_TYPST_FILES = ("cv.typ.j2", "_preamble.typ.j2", "_work_entry.typ.j2")

FORMATS = {
    "markdown": Format(
        "LLM-readable markdown for analysis and summarization",
        files=("cv.md.j2", "_work_entry.md.j2"),
        sections=True,
        enrichment=True,
        summarization=True,
    ),
    "latex": Format(
        "LaTeX document using moderncv package for typeset PDF generation",
        files=_LATEX_FILES,
    ),
    "tailored-latex": Format(
        "Job-tailored LaTeX CV with section reordering, entry filtering, and "
        "profile override. Accessed via get_tailored_cv tool.",
        files=_LATEX_FILES,
        sections=True,
    ),
    "html": Format(
        "One self-contained page in three looks, its sections opening up to "
        "three levels deep, with print CSS",
        files=(
            "cv.html.j2",
            "_cv_theme_choice.js.j2",
            "_cv_trail.html.j2",
            "_cv_intro.html.j2",
            "_cv_sections.html.j2",
            "_cv_entries.html.j2",
            "_cv_styles.css.j2",
            "_cv_print.css.j2",
            "_cv_scripts.js.j2",
            "_theme_markup.css.j2",
            "_theme_markup.js.j2",
            "_theme_blueprint.css.j2",
            "_theme_blueprint.js.j2",
            "_theme_squares.css.j2",
            "_theme_squares.js.j2",
        ),
        enrichment=True,
    ),
    "typst": Format(
        "Typst document using moderner-cv package for typeset PDF generation",
        files=_TYPST_FILES,
        enrichment=True,
    ),
    "tailored-typst": Format(
        "Job-tailored Typst CV with section reordering, entry filtering, and "
        "profile override. Accessed via get_tailored_cv tool with format='typst'.",
        files=_TYPST_FILES,
        sections=True,
    ),
}
