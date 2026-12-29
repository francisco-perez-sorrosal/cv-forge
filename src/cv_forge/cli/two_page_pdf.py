"""Compile the two-page PDF with `typst`, at the largest type that fits."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path

TYPST = "typst"
PAGES = 2
# Of the layout's 9.4 pt body: from 9.96 pt down to 8.65 pt, the smallest a
# reader should be given. Text that needs less is too long, not too big.
SCALES = tuple(step / 200 for step in range(212, 183, -1))
_LAYOUT = Path(__file__).parents[1] / "render" / "two_page"


class DoesNotFitError(RuntimeError):
    """The content needs more pages than allowed at the smallest type."""


def compile_two_page_pdf(content: Mapping[str, object], destination: Path) -> Path:
    """Write the PDF to *destination*. Only the bundled fonts are used.

    Compiles in a scratch directory, so a failed run leaves nothing behind.
    """
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        shutil.copy2(_LAYOUT / "cv.typ", root)
        shutil.copytree(_LAYOUT / "icons", root / "icons")
        (root / "content.json").write_text(json.dumps(content), encoding="utf-8")
        scale = next((s for s in SCALES if _page_count(root, s) <= PAGES), None)
        if scale is None:
            raise DoesNotFitError(
                f"the two-page CV does not fit {PAGES} pages at the smallest type; "
                "pick fewer statements"
            )
        pdf = root / "cv.pdf"
        # PDF/UA-1: tagged, so assistive technology and parsers read it in order.
        _typst(root, scale, "compile", "--pdf-standard", "ua-1", "cv.typ", pdf.name)
        shutil.copy2(pdf, destination)
    return destination


def _page_count(root: Path, scale: float) -> int:
    query = "query(<fit>).first().value"
    return int(_typst(root, scale, "eval", query, "--in", "cv.typ"))


def _typst(root: Path, scale: float, *command: str) -> str:
    fonts = ("--ignore-system-fonts", "--font-path", str(_LAYOUT / "fonts"))
    result = subprocess.run(
        [TYPST, *command, "--root", ".", *fonts, "--input", f"scale={scale}"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"typst failed (exit {result.returncode}):\n{result.stderr}")
    return result.stdout
