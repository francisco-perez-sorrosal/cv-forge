"""The looks the page can wear, and the files they may load from its own origin.

One document carries the content once and each theme restyles it. The page
names a theme in `<html data-theme="...">`: the default as rendered, another
when the script in the head picks one.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Theme:
    # Public: readers share a look as `?theme=<id>`, so an id is never renamed.
    id: str
    # What the page calls the look when it announces a switch.
    name: str


THEMES = (
    Theme("markup", "Marked-up print"),
    Theme("blueprint", "Plan set"),
    Theme("squares", "Nested squares"),
)
# The look of the page as rendered, which is all a reader without script sees.
DEFAULT_THEME = THEMES[0]

# Scripts a theme may ask the page to load, by the name it asks with. Every
# address is relative, so the page asks only the origin that served it, and
# carries its version, so a file never changes under its name. The files live
# in deploy/site/static/ and the page works in full when they are missing.
SCRIPT_ASSETS = {
    "gsap": "assets/vendor/gsap-3.15.1/gsap.min.js",
    "flip": "assets/vendor/gsap-3.15.1/Flip.min.js",
    "drawsvg": "assets/vendor/gsap-3.15.1/DrawSVGPlugin.min.js",
    "splittext": "assets/vendor/gsap-3.15.1/SplitText.min.js",
    "rough": "assets/vendor/roughjs-4.6.6/rough.js",
}


def theme_context() -> dict:
    """Template variables that choose, style and animate the page's look."""
    return {
        "themes": [asdict(theme) for theme in THEMES],
        "default_theme": DEFAULT_THEME.id,
        "script_assets": SCRIPT_ASSETS,
    }
