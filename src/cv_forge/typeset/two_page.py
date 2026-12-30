"""Typeset the two-page CV, in Typst or LaTeX, at the largest type that fits.

Every run happens in a scratch directory, so a failed run leaves nothing
behind. The source that made the PDF is packed with it, beside the fonts and
the command that compiles it anywhere else.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from cv_forge.render.two_page.latex import FONTS, two_page_latex

TYPST = "typst"
LUALATEX = "lualatex"
PAGES = 2
BODY_SIZE = 9.4
# Of the layout's 9.4 pt body: from 9.96 pt down to 8.65 pt, the smallest a
# reader should be given. Text that needs less is too long, not too big.
SCALES = tuple(step / 200 for step in range(212, 183, -1))
TIMEOUT_SECONDS = 90
PICTURE_PPI = 180
PROBES = 4
_ASSETS = Path(__file__).parents[1] / "render" / "two_page"
_FONTS = _ASSETS / "fonts"
_ARCHIVE_TIME = (2020, 1, 1, 0, 0, 0)

Content = Mapping[str, object]


class Layout(StrEnum):
    TYPST = "typst"
    LATEX = "latex"


class DoesNotFitError(RuntimeError):
    """The content needs more pages than allowed at the smallest type."""


class TypesettingError(RuntimeError):
    """The program is missing, failed or took too long."""


@dataclass(frozen=True)
class Typeset:
    """A CV that fits: its PDF, a picture of each page, and the source."""

    pdf: bytes
    pages: tuple[bytes, ...]
    source: bytes
    scale: float

    @property
    def type_size(self) -> float:
        return round(BODY_SIZE * self.scale, 2)


def typeset_two_page(content: Content, layout: Layout) -> Typeset:
    """The PDF, its pages as PNG and its source as a zip archive."""
    with _compiler(content, layout) as compiler:
        scale = _largest_fitting_scale(compiler)
        pdf = compiler.pdf(scale)
        return Typeset(
            pdf=pdf.read_bytes(),
            pages=compiler.pictures(),
            source=_archive(compiler, layout),
            scale=scale,
        )


def compile_two_page_pdf(content: Content, destination: Path) -> Path:
    """Write the Typst PDF to *destination*."""
    with _compiler(content, Layout.TYPST) as compiler:
        scale = _largest_fitting_scale(compiler)
        shutil.copy2(compiler.pdf(scale), destination)
    return destination


def missing_program(layout: Layout) -> str | None:
    """The name of a program *layout* needs and this machine lacks."""
    needed = (TYPST,) if layout is Layout.TYPST else (LUALATEX, TYPST)
    return next((name for name in needed if shutil.which(name) is None), None)


def _largest_fitting_scale(compiler: _Compiler) -> float:
    """Narrow the range of sizes, a few at a time side by side.

    Smaller type never takes more pages, so each round leaves only the sizes
    between the last that is too large and the first that fits.
    """
    too_large, fits = -1, len(SCALES)
    with ThreadPoolExecutor(PROBES) as pool:
        while fits - too_large > 1:
            step = max(1, (fits - too_large) // (PROBES + 1))
            tried = range(too_large + step, fits, step)[:PROBES]
            counts = pool.map(lambda i: compiler.page_count(SCALES[i]), tried)
            for index, pages in zip(tried, counts, strict=True):
                if pages <= PAGES:
                    fits = index
                    break
                too_large = index
    if fits == len(SCALES):
        raise DoesNotFitError(
            f"the two-page CV does not fit {PAGES} pages at the smallest type; "
            "pick fewer statements"
        )
    return SCALES[fits]


# --- The two programs ---


class _Compiler(ABC):
    """One layout at work in the scratch directory *root*."""

    def __init__(self, root: Path, content: Content) -> None:
        self.root = root
        self.content = content

    @abstractmethod
    def page_count(self, scale: float) -> int:
        """Called for several sizes at once."""

    @abstractmethod
    def pdf(self, scale: float) -> Path: ...

    @abstractmethod
    def picture_source(self) -> str:
        """The Typst file that draws the pages, once `pdf` has run."""

    @abstractmethod
    def source_files(self) -> tuple[str, ...]:
        """What compiles by itself beside `fonts/`, once `pdf` has run."""

    def pictures(self) -> tuple[bytes, ...]:
        """Each page as a PNG, sharp on a screen of double density."""
        resolution = ("--ppi", str(PICTURE_PPI))
        _run_typst(
            self.root, "compile", *resolution, self.picture_source(), "page-{p}.png"
        )
        return tuple(p.read_bytes() for p in sorted(self.root.glob("page-*.png")))


class _TypstCompiler(_Compiler):
    def __init__(self, root: Path, content: Content) -> None:
        super().__init__(root, content)
        shutil.copy2(_ASSETS / "cv.typ", root)
        shutil.copytree(_ASSETS / "icons", root / "icons")
        self._write_content(scale=1.0)

    def page_count(self, scale: float) -> int:
        query = "query(<fit>).first().value"
        return int(self._run(scale, "eval", query, "--in", "cv.typ"))

    def pdf(self, scale: float) -> Path:
        # The size found travels with the content, so the source on its own
        # compiles to these same pages.
        self._write_content(scale)
        # PDF/UA-1: tagged, so assistive technology and parsers read it in order.
        self._run(scale, "compile", "--pdf-standard", "ua-1", "cv.typ", "cv.pdf")
        return self.root / "cv.pdf"

    def picture_source(self) -> str:
        return "cv.typ"

    def source_files(self) -> tuple[str, ...]:
        return ("cv.typ", "content.json", "icons")

    def _write_content(self, scale: float) -> None:
        text = json.dumps({**self.content, "scale": scale}, ensure_ascii=False)
        (self.root / "content.json").write_text(text, encoding="utf-8")

    def _run(self, scale: float, *command: str) -> str:
        return _run_typst(self.root, *command, "--input", f"scale={scale}")


class _LatexCompiler(_Compiler):
    _PAGES_WRITTEN = re.compile(r"Output written on .*?\((\d+) pages?", re.DOTALL)

    def __init__(self, root: Path, content: Content) -> None:
        super().__init__(root, content)
        self._made: dict[str, int] = {}

    def page_count(self, scale: float) -> int:
        return self._run(scale, PAGES)[1]

    def pdf(self, scale: float) -> Path:
        # The footer states the total, which a CV shorter than two pages lacks.
        made, pages = self._run(scale, PAGES)
        if pages != PAGES:
            made, _ = self._run(scale, pages)
        pdf = made.replace(self.root / "cv.pdf")
        self._write_source("cv.tex", scale, pages, FONTS)
        # Typst places the pages of a PDF as pictures: no second PDF tool.
        (self.root / "pages.typ").write_text(
            "#set page(width: 612pt, height: 792pt, margin: 0pt)\n"
            f'#for n in range(1, {pages + 1}) {{ image("cv.pdf", page: n) }}\n',
            encoding="utf-8",
        )
        return pdf

    def picture_source(self) -> str:
        return "pages.typ"

    def source_files(self) -> tuple[str, ...]:
        return ("cv.tex",)

    def _run(self, scale: float, pages: int) -> tuple[Path, int]:
        """The PDF at *scale* and the pages it took, compiled once each."""
        job = f"at-{round(scale * 1000)}-of-{pages}"
        if job not in self._made:
            # LaTeX caches what it learns of a font under the font's address,
            # so it reads them where they always are: 5 seconds against 1.
            source = f"{job}.tex"
            self._write_source(source, scale, pages, f"{_FONTS.as_posix()}/")
            options = ("-no-shell-escape", "-interaction=nonstopmode")
            output = _run(self.root, LUALATEX, *options, "-halt-on-error", source)
            written = self._PAGES_WRITTEN.search(output)
            if written is None:
                raise TypesettingError("LaTeX wrote no pages")
            self._made[job] = int(written[1])
        return self.root / f"{job}.pdf", self._made[job]

    def _write_source(self, name: str, scale: float, pages: int, fonts: str) -> None:
        source = two_page_latex(self.content, scale, pages=pages, fonts=fonts)
        (self.root / name).write_text(source, encoding="utf-8")


_COMPILERS: dict[Layout, type[_Compiler]] = {
    Layout.TYPST: _TypstCompiler,
    Layout.LATEX: _LatexCompiler,
}


@contextmanager
def _compiler(content: Content, layout: Layout) -> Iterator[_Compiler]:
    if name := missing_program(layout):
        raise TypesettingError(f"{name} is not installed")
    with tempfile.TemporaryDirectory() as scratch:
        yield _COMPILERS[layout](Path(scratch), content)


def _run_typst(root: Path, *command: str) -> str:
    fonts = ("--ignore-system-fonts", "--font-path", str(_FONTS))
    return _run(root, TYPST, *command, "--root", ".", *fonts)


def _run(root: Path, *command: str) -> str:
    # `p`: TeX may open files below its own directory only.
    environment = {**os.environ, "openin_any": "p", "openout_any": "p"}
    try:
        result = subprocess.run(
            command,
            cwd=root,
            env=environment,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        raise TypesettingError(
            f"{command[0]} took more than {TIMEOUT_SECONDS} seconds"
        ) from exc
    if result.returncode != 0:
        told = (result.stderr or result.stdout)[-2000:]
        raise TypesettingError(f"{command[0]} failed ({result.returncode}):\n{told}")
    return result.stdout


# --- The source on its own ---

_HOW_TO_COMPILE = {
    Layout.TYPST: "typst compile --ignore-system-fonts --font-path fonts cv.typ\n",
    Layout.LATEX: "latexmk -lualatex cv.tex\n",
}


def _archive(compiler: _Compiler, layout: Layout) -> bytes:
    """The source, its fonts and the command that compiles them, as a zip."""
    paths = [compiler.root / name for name in compiler.source_files()]
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        _add(archive, "README.txt", _HOW_TO_COMPILE[layout].encode())
        for path in [*paths, _FONTS]:
            files = sorted(path.rglob("*")) if path.is_dir() else [path]
            for file in files:
                name = file.relative_to(path.parent).as_posix()
                _add(archive, name, file.read_bytes())
    return packed.getvalue()


def _add(archive: zipfile.ZipFile, name: str, content: bytes) -> None:
    """A fixed date, so the same CV always packs to the same bytes."""
    entry = zipfile.ZipInfo(name, _ARCHIVE_TIME)
    entry.compress_type = zipfile.ZIP_DEFLATED
    archive.writestr(entry, content)
