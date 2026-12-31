"""Approved CVs, as they were on the day: what was sent can always be read again."""

from __future__ import annotations

import json
import re
from contextlib import suppress
from dataclasses import dataclass
from itertools import count
from pathlib import Path

from cv_forge.typeset.two_page import Content, Typeset

_NOT_FOR_A_FILENAME = re.compile(r"[^\w.-]+", re.ASCII)
_CONTENT = "content.json"
_OFFER = "offer.txt"
_PDF = "cv.pdf"
_SOURCE = "source.zip"


@dataclass(frozen=True, slots=True)
class ApprovedCv:
    """One approved version, read back from disk."""

    folder: Path

    @property
    def content(self) -> Content:
        text = (self.folder / _CONTENT).read_text(encoding="utf-8")
        content: Content = json.loads(text)
        return content

    @property
    def pdf(self) -> Path:
        return self.folder / _PDF

    @property
    def source(self) -> Path:
        return self.folder / _SOURCE

    @property
    def stem(self) -> str:
        """What its files are called where somebody else sees them."""
        name = _NOT_FOR_A_FILENAME.sub("_", str(self.content["name"])).strip("_")
        return f"{name}_CV"


class ApprovedFiles:
    def __init__(self, root: Path) -> None:
        self._root = root

    def keep(
        self, desk: str, revision: int, content: Content, made: Typeset, offer: str
    ) -> str:
        """Write a copy and return its name. No copy is ever written over."""
        folder = self._new_folder(self._root / desk, revision)
        (folder / _OFFER).write_text(offer, encoding="utf-8")
        (folder / _PDF).write_bytes(made.pdf)
        (folder / _SOURCE).write_bytes(made.source)
        # Last, because its presence says that the others are there.
        (folder / _CONTENT).write_text(
            json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        return folder.name

    def find(self, desk: str, name: str) -> ApprovedCv | None:
        folder = self._root / desk / name
        return ApprovedCv(folder) if (folder / _CONTENT).is_file() else None

    def _new_folder(self, desk: Path, revision: int) -> Path:
        """A version may be approved again after the CV data changed."""
        # One at a time: `mkdir` gives its mode to the last folder only.
        for parent in (self._root, desk):
            parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        for time in count(1):
            name = f"version-{revision}" + (f"-{time}" if time > 1 else "")
            with suppress(FileExistsError):
                (desk / name).mkdir(mode=0o700)
                return desk / name
        raise AssertionError("count() does not end")
