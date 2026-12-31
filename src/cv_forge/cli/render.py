"""`cv-forge render`: write the CV in one or more formats."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from cv_forge.cli.data_dir import add_data_dir_option, load_data_dir, origin_of
from cv_forge.cli.output import (
    CommandError,
    output_entry,
    print_findings,
    print_outputs,
)
from cv_forge.cli.validate import two_page_findings
from cv_forge.data.local import TWO_PAGE_FILENAME, load_two_page_spec
from cv_forge.data.store import ResumeStore
from cv_forge.models.two_page import TwoPageSpec
from cv_forge.render.context import CONTACT_STAND_IN
from cv_forge.render.renderers import (
    render_html,
    render_latex,
    render_markdown,
    render_typst,
)
from cv_forge.render.two_page.content import TwoPageSpecError, two_page_content
from cv_forge.typeset.two_page import TYPST, DoesNotFitError, compile_two_page_pdf

ASSET_STEM = "FranciscoPerezSorrosal_CV"
DEFAULT_OUT = Path("rendered-cv")
LATEXMK = "latexmk"
ALL = "all"
PDF = "pdf"
TWO_PAGE = "two-page"
# The formats that are text: the extension of the file, and what writes it.
_SOURCES: dict[str, tuple[str, Callable[[ResumeStore], str]]] = {
    "md": ("md", render_markdown),
    "html": ("html", render_html),
    "tex": ("tex", render_latex),
    "typst": ("typ", render_typst),
}
_FORMATS = (*_SOURCES, PDF, TWO_PAGE)

_NO_LATEXMK = """\
cannot produce pdf -- latexmk is not on PATH.
  -f pdf renders LaTeX and compiles it with latexmk (TinyTeX + moderncv).
  To fix:  curl -sL https://yihui.org/tinytex/install-bin-unix.sh | sh
    or:    cv-forge render -f tex          # source only, no compiler needed"""
_NO_TYPST = """\
cannot produce the two-page PDF -- typst is not on PATH.
  To fix:  pixi run -e dev cv-forge render ...    # the dev environment brings it"""


def add_to(
    commands: argparse._SubParsersAction, shared: argparse.ArgumentParser
) -> None:
    parser = commands.add_parser(
        "render", help="Render CV data to one or more output formats", parents=[shared]
    )
    parser.add_argument(
        "-f",
        "--format",
        required=True,
        metavar="FMT",
        help="Comma list of formats (md,html,tex,typst,pdf,two-page) or 'all'",
    )
    parser.add_argument(
        "-o",
        "--out",
        default=None,
        metavar="DIR|-",
        help=f"Output directory (default: {DEFAULT_OUT}), or '-' for stdout",
    )
    add_data_dir_option(parser)
    parser.add_argument(
        "--release-tag",
        default=None,
        metavar="TAG",
        help="Embed a release tag in HTML output (meta tag + footer line); "
        "other formats accept but ignore it",
    )
    parser.set_defaults(run=run)


def run(args: argparse.Namespace) -> int:
    formats = _formats_asked_for(args.format)
    if PDF in formats:
        _require(LATEXMK, _NO_LATEXMK)
    data_dir, snapshot = load_data_dir(args)
    two_page = load_two_page_spec(data_dir) if TWO_PAGE in formats else None
    if args.format == ALL and two_page is None:
        formats.remove(TWO_PAGE)
    if TWO_PAGE in formats:
        if two_page is None:
            raise CommandError(
                f"{TWO_PAGE_FILENAME} not found in {data_dir} "
                "(it says what the two-page CV holds)"
            )
        _require(TYPST, _NO_TYPST)

    cv = _Cv(
        ResumeStore(snapshot.resume, snapshot.semantics), two_page, args.release_tag
    )
    if args.out == "-":
        if args.json or len(formats) != 1 or formats[0] not in _SOURCES:
            raise CommandError("-o - requires exactly one non-pdf format and no --json")
        sys.stdout.write(cv.source(formats[0]))
        return 0

    out_dir = Path(args.out) if args.out else DEFAULT_OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        outputs = [output_entry(name, cv.write(name, out_dir)) for name in formats]
    except TwoPageSpecError as exc:
        print_findings(two_page_findings(exc))
        return 3
    except DoesNotFitError as exc:
        raise CommandError(str(exc), exit_code=3) from exc
    print_outputs(
        "render",
        origin_of(data_dir),
        outputs,
        as_json=args.json,
        release_tag=args.release_tag,
    )
    return 0


def _formats_asked_for(asked: str) -> list[str]:
    if asked == ALL:
        return list(_FORMATS)
    formats = [name.strip() for name in asked.split(",")]
    if any(name not in _FORMATS for name in formats):
        choices = ", ".join(_FORMATS)
        raise CommandError(
            f"unknown format in '{asked}' (choose from {choices}, or 'all')"
        )
    return formats


def _require(program: str, otherwise: str) -> None:
    if shutil.which(program) is None:
        raise CommandError(otherwise, exit_code=5)


@dataclass(frozen=True, slots=True)
class _Cv:
    """The CV, to be written in any of its formats."""

    store: ResumeStore
    two_page: TwoPageSpec | None
    release_tag: str | None

    def source(self, name: str) -> str:
        """The text of a format. Only the web page says which release it is."""
        if name == "html":
            return render_html(self.store, release_tag=self.release_tag)
        _, renderer = _SOURCES[name]
        return renderer(self.store)

    def write(self, name: str, out_dir: Path) -> Path:
        if name == PDF:
            return _compile_latex(self.source("tex"), out_dir / f"{ASSET_STEM}.pdf")
        if name == TWO_PAGE and self.two_page:
            content = two_page_content(
                self.store.resume, self.two_page, CONTACT_STAND_IN
            )
            return compile_two_page_pdf(content, out_dir / f"{ASSET_STEM}_2pages.pdf")
        extension, _ = _SOURCES[name]
        path = out_dir / f"{ASSET_STEM}.{extension}"
        path.write_bytes(self.source(name).encode())
        return path


def _compile_latex(source: str, pdf: Path) -> Path:
    """Compile in a scratch directory: `latexmk` leaves many files behind."""
    with tempfile.TemporaryDirectory() as scratch:
        tex = Path(scratch) / f"{ASSET_STEM}.tex"
        tex.write_text(source, encoding="utf-8")
        result = subprocess.run(
            [
                LATEXMK,
                "-pdf",
                "-interaction=nonstopmode",
                f"-output-directory={scratch}",
                str(tex),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"latexmk failed (exit {result.returncode}):\n"
                f"{result.stdout}\n{result.stderr}"
            )
        shutil.copy2(tex.with_suffix(".pdf"), pdf)
    return pdf
