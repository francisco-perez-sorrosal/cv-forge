"""The looks and the windows the browser tests are run through."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from cv_forge.render.html_themes import THEMES

LOOKS = tuple(theme.id for theme in THEMES)


@dataclass(frozen=True)
class Window:
    name: str
    width: int
    height: int

    @property
    def viewport(self) -> dict[str, int]:
        return {"width": self.width, "height": self.height}


DESKTOP = Window("desktop", 1440, 900)
TABLET = Window("tablet", 768, 1024)
PHONE = Window("phone", 390, 844)
WINDOWS = (DESKTOP, TABLET, PHONE)

every_look = pytest.mark.parametrize("look", LOOKS)
every_window = pytest.mark.parametrize("window", WINDOWS, ids=lambda w: w.name)
