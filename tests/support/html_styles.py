"""Reads the page's stylesheet the way a browser applies it.

Rules are told apart by the medium they apply on and by the theme they
belong to. Nothing here knows how the page was rendered.
"""

from __future__ import annotations

import re

# --- Style rules ---

_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
# Blocks that group rules without changing what they select.
_GROUPING = ("@media", "@layer", "@supports")


def _squash(text: str) -> str:
    return " ".join(text.split())


def _blocks(css: str) -> list[tuple[str, str]]:
    """(prelude, body) of every top-level ``prelude { body }`` block in *css*."""
    blocks, depth, prelude_start, body_start = [], 0, 0, 0
    for position, character in enumerate(css):
        if character == "{":
            if depth == 0:
                prelude = _squash(css[prelude_start:position])
                body_start = position + 1
            depth += 1
        elif character == "}":
            depth -= 1
            if depth == 0:
                blocks.append((prelude, css[body_start:position]))
                prelude_start = position + 1
    return blocks


def _walk(css: str, *, in_print: bool) -> list[tuple[str, str, bool]]:
    """(selector, declarations, applies in print) of every style rule in *css*.

    Rules are found at any depth of grouping. Keyframes are left out, as
    they describe a passing state, and so are font faces and page boxes,
    which select nothing.
    """
    rules = []
    for prelude, body in _blocks(css):
        if prelude.startswith(_GROUPING):
            printed = in_print or (prelude.startswith("@media") and "print" in prelude)
            rules += _walk(body, in_print=printed)
        elif not prelude.startswith("@"):
            rules.append((prelude, body, in_print))
    return rules


def _rules(css: str, *, for_print: bool) -> list[tuple[str, str]]:
    walked = _walk(_CSS_COMMENT.sub("", css), in_print=False)
    return [(sel, body) for sel, body, printed in walked if printed == for_print]


def screen_rules(css: str) -> list[tuple[str, str]]:
    return _rules(css, for_print=False)


def print_rules(css: str) -> list[tuple[str, str]]:
    return _rules(css, for_print=True)


def declarations(body: str) -> set[tuple[str, str]]:
    pairs = (d.split(":", 1) for d in body.split(";") if ":" in d)
    return {
        (name.strip(), value.replace("!important", "").strip()) for name, value in pairs
    }


# Declarations that keep an element from being seen.
HIDING_DECLARATIONS = frozenset(
    {("opacity", "0"), ("visibility", "hidden"), ("display", "none")}
    | {("content-visibility", "hidden"), ("max-height", "0"), ("height", "0")}
)


def selectors_hidden(rules: list[tuple[str, str]]) -> list[str]:
    return [
        selector for selector, body in rules if declarations(body) & HIDING_DECLARATIONS
    ]


def selectors(prelude: str) -> list[str]:
    """The selectors of one rule: its prelude cut at every top-level comma."""
    cut, depth, start = [], 0, 0
    for position, character in enumerate(prelude):
        if character in "([":
            depth += 1
        elif character in ")]":
            depth -= 1
        elif character == "," and depth == 0:
            cut.append(prelude[start:position].strip())
            start = position + 1
    return [*cut, prelude[start:].strip()]


# --- Themes ---


def theme_scope(theme_id: str) -> str:
    """How a theme's rules select the page: by the attribute on the root."""
    return f':root[data-theme="{theme_id}"]'


def unscoped(css: str, theme_id: str) -> list[str]:
    """Selectors of a theme's stylesheet that reach beyond the theme.

    Every selector must start with the theme's scope, in print as on screen.
    """
    walked = _walk(_CSS_COMMENT.sub("", css), in_print=False)
    return [
        selector
        for prelude, _, _ in walked
        for selector in selectors(prelude)
        if not selector.startswith(theme_scope(theme_id))
    ]


def keyframes_named(css: str) -> list[str]:
    """The name of every animation *css* defines, at any depth of grouping."""
    return re.findall(r"@keyframes\s+([\w-]+)", _CSS_COMMENT.sub("", css))


def font_files(css: str) -> list[str]:
    """Every file *css* names in a ``url()``."""
    targets = re.findall(r"""url\(\s*["']?([^"')]+)["']?\s*\)""", css)
    return [target for target in targets if not target.startswith("data:")]


_HEX_TOKEN = re.compile(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]{6})\b")


def theme_tokens(css: str, theme_id: str) -> dict[str, str]:
    """Custom property name -> hex color, as the theme sets them on the root.

    A theme declares its palette once. A later rule on the root (inside a
    media block, to resize something for a narrow or short window) may set
    lengths, never a color: a second palette would go unmeasured.
    """
    palette, *later = [
        body
        for selector, body in screen_rules(css)
        if selector == theme_scope(theme_id)
    ]
    recoloured = [body for body in later if _HEX_TOKEN.findall(body)]
    if recoloured:
        raise ValueError(f"{theme_id} sets colors on its root more than once")
    return dict(_HEX_TOKEN.findall(palette))


def text_on_surface_pairs(tokens: dict[str, str]) -> list[tuple[str, str]]:
    """(text token, surface token) for every pairing a theme's tokens declare.

    A token named ``ink…`` or ``accent`` is text and may sit on the ground
    and on every ``surface…``. A token named ``on-<name>`` is text for the
    one surface ``<name>``.
    """
    text = [name for name in tokens if name.startswith("ink") or name == "accent"]
    surfaces = [
        name for name in tokens if name == "ground" or name.startswith("surface")
    ]
    general = [(ink, surface) for ink in text for surface in surfaces]
    paired = [(name, name[3:]) for name in tokens if name.startswith("on-")]
    return general + paired


def _luminance(color: str) -> float:
    """Relative luminance of a ``#rrggbb`` color, as WCAG 2 defines it."""
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(color: str, other: str) -> float:
    lighter, darker = sorted((_luminance(color), _luminance(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


# --- Scripts, read as text ---


def unguarded(source: str, name: str) -> list[int]:
    """Positions where *source* uses *name* outside every ``try`` block.

    Read from the text alone: a block runs from the brace after ``try`` to
    the brace that closes it.
    """
    guarded: list[range] = []
    for opening in re.finditer(r"\btry\s*\{", source):
        depth, position = 1, opening.end()
        while depth and position < len(source):
            depth += {"{": 1, "}": -1}.get(source[position], 0)
            position += 1
        guarded.append(range(opening.end(), position))
    uses = [found.start() for found in re.finditer(re.escape(name), source)]
    return [use for use in uses if not any(use in block for block in guarded)]
