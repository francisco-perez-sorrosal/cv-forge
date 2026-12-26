"""Reads a rendered HTML page the way a browser hands it on.

The page tests assert on what a reader, a search engine or a printer gets:
the element tree, the text in and out of panels, the head metadata and the
rules of the stylesheet. Nothing here knows how the page was rendered.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import unquote
from xml.etree import ElementTree

# --- The page as a browser takes it apart ---

# Elements that never take an end tag.
VOID_ELEMENTS = frozenset(
    "area base br col embed hr img input link meta source track wbr".split()
)

HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})


@dataclass(frozen=True)
class Element:
    tag: str
    attributes: dict[str, str]
    ancestors: tuple[Element, ...]


@dataclass(frozen=True)
class Text:
    content: str
    ancestors: tuple[Element, ...]


@dataclass(frozen=True)
class Page:
    """A rendered page as a reader's browser takes it apart."""

    elements: tuple[Element, ...]
    texts: tuple[Text, ...]
    # End tags that did not close the innermost open element.
    misnested: tuple[str, ...]


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.elements: list[Element] = []
        self.texts: list[Text] = []
        self.misnested: list[str] = []
        self._open: list[Element] = []

    def handle_starttag(self, tag, attrs):
        attributes = {name: value or "" for name, value in attrs}
        element = Element(tag, attributes, tuple(self._open))
        self.elements.append(element)
        if tag not in VOID_ELEMENTS:
            self._open.append(element)

    def handle_endtag(self, tag):
        if not self._open or self._open[-1].tag != tag:
            self.misnested.append(tag)
            return
        self._open.pop()

    def handle_data(self, data):
        if data.strip():
            self.texts.append(Text(data, tuple(self._open)))


def parse_page(markup: str) -> Page:
    parser = _PageParser()
    parser.feed(markup)
    parser.close()
    return Page(tuple(parser.elements), tuple(parser.texts), tuple(parser.misnested))


# --- Elements and their text ---


def _squash(text: str) -> str:
    """Collapse whitespace, so wrapped markup compares equal to one-line data."""
    return " ".join(text.split())


def _matches(element: Element, selector: str) -> bool:
    """Whether *element* is the tag, or carries the ``.class``, *selector* names."""
    if selector.startswith("."):
        return selector[1:] in element.attributes.get("class", "").split()
    return element.tag == selector


def elements(page: Page, tag: str, **attributes: str) -> list[Element]:
    """The *tag* elements that carry every one of *attributes*."""
    wanted = attributes.items()
    return [e for e in page.elements if e.tag == tag and wanted <= e.attributes.items()]


def _is_inside(text: Text, selector: str) -> bool:
    return any(_matches(ancestor, selector) for ancestor in text.ancestors)


def _is_visible(text: Text) -> bool:
    return _is_inside(text, "body") and not (
        _is_inside(text, "script") or _is_inside(text, "style")
    )


def visible_text(page: Page) -> str:
    return _squash(" ".join(t.content for t in page.texts if _is_visible(t)))


def text_inside(page: Page, selector: str) -> str:
    return _squash(" ".join(t.content for t in page.texts if _is_inside(t, selector)))


def text_outside(page: Page, selector: str) -> str:
    outside = [
        t.content for t in page.texts if _is_visible(t) and not _is_inside(t, selector)
    ]
    return _squash(" ".join(outside))


def texts_of(page: Page, selector: str) -> list[str]:
    """The text nodes that sit directly in an element *selector* matches."""
    return [
        _squash(t.content)
        for t in page.texts
        if t.ancestors and _matches(t.ancestors[-1], selector)
    ]


def first_children(page: Page, tag: str) -> list[str]:
    """The tag of the first child element of every *tag* element."""
    return [
        child.tag
        for parent, child in zip(page.elements, page.elements[1:])
        if parent.tag == tag and child.ancestors[-1:] == (parent,)
    ]


def headings_inside(page: Page, selector: str) -> list[str]:
    return [
        e.tag
        for e in page.elements
        if e.tag in HEADINGS and any(_matches(a, selector) for a in e.ancestors)
    ]


def outline(page: Page) -> list[tuple[str, list[str]]]:
    """Every element with the names of its attributes, in document order."""
    return [(e.tag, sorted(e.attributes)) for e in page.elements]


# --- What a text holds ---

_ENTITY = re.compile(r"&(?:[A-Za-z][A-Za-z0-9]*|#[0-9]+|#x[0-9A-Fa-f]+);")


def entity_lookalikes(text: str) -> list[str]:
    """Entities still spelled out after the browser has decoded the markup once."""
    return _ENTITY.findall(text)


def doubled_full_stops(text: str) -> list[str]:
    return re.findall(r"\S*\.\.\S*", text)


def absent(expected: list[str], text: str) -> list[str]:
    return [item for item in expected if _squash(item) not in text]


def present(unwanted: list[str], text: str) -> list[str]:
    return [item for item in unwanted if item in text]


def not_appearing_once(expected: list[str], text: str) -> list[tuple[str, int]]:
    counts = [(item, text.count(_squash(item))) for item in expected]
    return [(item, count) for item, count in counts if count != 1]


# --- Panels and the publication list ---


def labelled_panels(page: Page) -> list[tuple[str, str]]:
    """(label, text held) of every disclosure panel on the page."""
    panels = []
    for details in elements(page, "details"):
        inside = [t for t in page.texts if any(a is details for a in t.ancestors)]
        label = [t.content for t in inside if _is_inside(t, "summary")]
        held = [t.content for t in inside if not _is_inside(t, "summary")]
        panels.append((_squash(" ".join(label)), _squash(" ".join(held))))
    return panels


_OUTCOMES_IN_LABEL = re.compile(r"(\d+) more outcomes?\b")


def labels_miscounting(outcomes: list[str], panels: list[tuple[str, str]]) -> list[str]:
    """Labels that state another number of *outcomes* than their panel holds."""
    return [
        label
        for label, held in panels
        if _outcomes_stated(label) != len(outcomes) - len(absent(outcomes, held))
    ]


def _outcomes_stated(label: str) -> int:
    stated = _OUTCOMES_IN_LABEL.search(label)
    return int(stated.group(1)) if stated else 0


def publications_listed(page: Page) -> list[str]:
    """Titles in the list headed 'Publications', in reading order."""
    titles = [t for t in page.texts if _matches(t.ancestors[-1], ".achievement-title")]
    return [
        _squash(t.content) for t in titles if _heading_before(page, t) == "Publications"
    ]


def _heading_before(page: Page, text: Text) -> str:
    """The last heading the page shows before *text*."""
    headings = [
        t
        for t in page.texts[: page.texts.index(text)]
        if t.ancestors[-1].tag in HEADINGS
    ]
    return _squash(headings[-1].content) if headings else ""


# --- Styles, script and head metadata ---


def stylesheet(page: Page) -> str:
    return "\n".join(t.content for t in page.texts if _is_inside(t, "style"))


def script_blocks(page: Page, *, json_ld: bool) -> list[str]:
    """The structured data blocks, or the blocks the browser runs."""
    scripts = [
        (t.ancestors[-1], t.content) for t in page.texts if _is_inside(t, "script")
    ]
    return [
        content
        for script, content in scripts
        if (script.attributes.get("type") == "application/ld+json") == json_ld
    ]


def script(page: Page) -> str:
    return "\n".join(script_blocks(page, json_ld=False))


def structured_data(page: Page) -> dict:
    (block,) = script_blocks(page, json_ld=True)
    return json.loads(block)


def meta_content(page: Page, name: str) -> str:
    (meta,) = elements(page, "meta", name=name)
    return meta.attributes["content"]


def head_metadata(page: Page) -> str:
    """What search engines and link previews read: description and structured data."""
    return meta_content(page, "description") + json.dumps(
        structured_data(page), ensure_ascii=False
    )


def icon_text(page: Page) -> str:
    """The text the page's icon draws: a URL-encoded SVG inside a data URI."""
    (icon,) = elements(page, "link", rel="icon")
    _, _, encoded = icon.attributes["href"].partition(",")
    return "".join(ElementTree.fromstring(unquote(encoded)).itertext())


# --- Where a value can land ---


def _tab_title(page: Page) -> str:
    return text_inside(page, "title")


def _attribute_values(page: Page) -> str:
    return " ".join(value for e in page.elements for value in e.attributes.values())


def _structured_strings(page: Page) -> str:
    return " ".join(_strings_in(structured_data(page)))


def _strings_in(node: object) -> list[str]:
    """Every string a decoded JSON value holds, at any depth."""
    if isinstance(node, dict):
        return [found for value in node.values() for found in _strings_in(value)]
    if isinstance(node, list):
        return [found for item in node for found in _strings_in(item)]
    return [node] if isinstance(node, str) else []


# Where a value can land, and how to read it back as a browser would.
PAGE_PARTS = {
    "text": visible_text,
    "tab title": _tab_title,
    "attribute values": _attribute_values,
    "structured data": _structured_strings,
}


def read_part(page: Page, part: str) -> str:
    """What a browser hands on from one *part* of the page."""
    return PAGE_PARTS[part](page)


# --- What the browser fetches ---

# Attributes whose value the browser fetches when it meets the element.
FETCHING_ATTRIBUTES = ("src", "srcset", "poster", "data")

# A quoted target is taken whole, so a ``url()`` written inside a data URI is
# not mistaken for a second fetch.
_CSS_URL = re.compile(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*))\s*\)""")


def loads_beyond_the_page(page: Page) -> list[str]:
    """Everything the browser would fetch that is not carried in the page itself."""
    styles = stylesheet(page)
    fetched = [
        e.attributes[name]
        for e in page.elements
        for name in FETCHING_ATTRIBUTES
        if name in e.attributes
    ]
    fetched += [
        e.attributes["href"]
        for e in page.elements
        if e.tag == "link" and "href" in e.attributes
    ]
    fetched += ["".join(target) for target in _CSS_URL.findall(styles)]
    fetched += re.findall(r"@import\s+[\"']([^\"']+)", styles)
    fetched += re.findall(r"https?://[^\s\"']+", script(page))
    return [target for target in fetched if not target.startswith("data:")]


# --- Style rules ---

_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)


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


def _rules(css: str, *, for_print: bool) -> list[tuple[str, str]]:
    """(selector, declarations) of the style rules that apply on one medium.

    Keyframes are left out: they describe a passing state, not a resting one.
    """
    rules = []
    for prelude, body in _blocks(_CSS_COMMENT.sub("", css)):
        if prelude.startswith("@media"):
            if ("print" in prelude) == for_print:
                rules += _blocks(body)
        elif not prelude.startswith("@") and not for_print:
            rules.append((prelude, body))
    return rules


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


def default_palette(css: str) -> dict[str, str]:
    """Custom property name -> hex color, as the stylesheet's ``:root`` sets them."""
    (root,) = [body for selector, body in screen_rules(css) if selector == ":root"]
    return dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]{6})\b", root))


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
