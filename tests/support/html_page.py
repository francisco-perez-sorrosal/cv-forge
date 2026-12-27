"""Reads a rendered HTML page the way a browser hands it on.

The page tests assert on what a reader, a search engine or a printer gets:
the element tree, the text in and out of panels, the head metadata and the
rules of the stylesheet. Nothing here knows how the page was rendered.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import unquote
from xml.etree import ElementTree

# --- The page as a browser takes it apart ---

# Elements that never take an end tag.
VOID_ELEMENTS = frozenset(
    "area base br col embed hr img input link meta source track wbr".split()
)

HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})


# Elements that sit inside a line of text. Any other element starts and ends
# a block, which a reader sees as a break between the words around it.
INLINE_ELEMENTS = frozenset(
    "a abbr b cite code em i mark q s small span strong sub sup time u".split()
)


# A node is itself, not its content: two nodes are equal only when they are
# the same node, and a node prints without the chain of everything around it.
@dataclass(frozen=True, eq=False)
class Element:
    tag: str
    attributes: dict[str, str]
    ancestors: tuple[Element, ...] = field(repr=False)


@dataclass(frozen=True, eq=False)
class Text:
    """A run of text. It starts with a space when a reader sees a break before it."""

    content: str
    ancestors: tuple[Element, ...] = field(repr=False)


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
        # Whether a break (white space, or the edge of a block) has passed
        # since the last text: inline markup alone joins words, as on screen.
        self._after_break = False

    def handle_starttag(self, tag, attrs):
        attributes = {name: value or "" for name, value in attrs}
        element = Element(tag, attributes, tuple(self._open))
        self.elements.append(element)
        self._after_break |= tag not in INLINE_ELEMENTS
        if tag not in VOID_ELEMENTS:
            self._open.append(element)

    def handle_endtag(self, tag):
        self._after_break |= tag not in INLINE_ELEMENTS
        if not self._open or self._open[-1].tag != tag:
            self.misnested.append(tag)
            return
        self._open.pop()

    def handle_data(self, data):
        if not data.strip():
            self._after_break = True
            return
        content = f" {data}" if self._after_break else data
        self.texts.append(Text(content, tuple(self._open)))
        self._after_break = False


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
    """Whether *element* is what *selector* names.

    A selector is a tag (``details``), a class (``.entry``), an attribute
    (``[hidden]``) or an attribute with its value (``[data-level=2]``).
    """
    if selector.startswith("."):
        return selector[1:] in element.attributes.get("class", "").split()
    if selector.startswith("["):
        name, _, value = selector[1:-1].partition("=")
        return name in element.attributes and value in ("", element.attributes[name])
    return element.tag == selector


def matching(page: Page, selector: str) -> list[Element]:
    """Every element *selector* names, in document order."""
    return [e for e in page.elements if _matches(e, selector)]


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


def _read(texts) -> str:
    """The words of *texts* as a reader gets them, breaks and all."""
    return _squash("".join(t.content for t in texts))


def visible_text(page: Page) -> str:
    return _read(t for t in page.texts if _is_visible(t))


def text_inside(page: Page, selector: str) -> str:
    return _read(t for t in page.texts if _is_inside(t, selector))


def text_outside(page: Page, selector: str) -> str:
    return _read(
        t for t in page.texts if _is_visible(t) and not _is_inside(t, selector)
    )


def _within(node: Element | Text, element: Element) -> bool:
    return any(ancestor is element for ancestor in node.ancestors)


def text_of(page: Page, element: Element) -> str:
    """Everything a reader gets from inside one *element*."""
    return _read(t for t in page.texts if _within(t, element))


def texts_within(page: Page, selector: str) -> list[str]:
    """The whole text of each element *selector* names, in document order."""
    return [text_of(page, element) for element in matching(page, selector)]


def texts_of(page: Page, selector: str) -> list[str]:
    """The text nodes that sit directly in an element *selector* matches."""
    return [
        _squash(t.content)
        for t in page.texts
        if t.ancestors and _matches(t.ancestors[-1], selector)
    ]


def links_within(page: Page, selector: str) -> list[Element]:
    """The links inside the elements *selector* names, in document order."""
    return [
        link
        for link in elements(page, "a")
        if any(_matches(ancestor, selector) for ancestor in link.ancestors)
    ]


def first_children(page: Page, tag: str) -> list[str]:
    """The tag of the first child element of every *tag* element."""
    return [
        child.tag
        for parent, child in zip(page.elements, page.elements[1:])
        if parent.tag == tag and child.ancestors and child.ancestors[-1] is parent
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


def not_among(items: list[str], pool: list[str]) -> list[str]:
    """The *items* that are not, whole, one of *pool*."""
    return [item for item in items if item not in pool]


def not_appearing_once(expected: list[str], text: str) -> list[tuple[str, int]]:
    counts = [(item, text.count(_squash(item))) for item in expected]
    return [(item, count) for item, count in counts if count != 1]


# --- Entries, their faces and their panels ---

# An entry is a tile, a role or a project: an element that carries its level.
ENTRY_LEVELS = (1, 2, 3)


def entries(page: Page, level: int | None = None) -> list[Element]:
    """The entries of the page, or only those of one *level*."""
    selector = "[data-level]" if level is None else f"[data-level={level}]"
    return matching(page, selector)


def entry_with_id(page: Page, entry_id: str) -> Element:
    (entry,) = [e for e in entries(page) if e.attributes.get("id") == entry_id]
    return entry


def panel_of(page: Page, entry: Element) -> Element | None:
    """The disclosure an entry opens: the <details> among its children, if any."""
    panels = [
        e
        for e in page.elements
        if e.tag == "details" and e.ancestors and e.ancestors[-1] is entry
    ]
    return panels[0] if panels else None


def _enclosing_entry(element: Element) -> Element | None:
    """The nearest entry around *element*."""
    around = [a for a in element.ancestors if "data-level" in a.attributes]
    return around[-1] if around else None


def parent_level(entry: Element) -> int:
    """The level of the entry around *entry*; 0 for a tile of the overview."""
    parent = _enclosing_entry(entry)
    return int(parent.attributes["data-level"]) if parent else 0


def face_text(page: Page, entry: Element) -> str:
    """What an entry shows before its own panel is opened."""
    panel = panel_of(page, entry)
    return _read(
        t for t in page.texts if _within(t, entry) and not (panel and _within(t, panel))
    )


def faces(page: Page, level: int) -> str:
    """The faces of every entry of one *level*, read one after another."""
    return " ".join(face_text(page, entry) for entry in entries(page, level))


def panel_label(page: Page, entry: Element) -> str:
    """The words of the control that opens an entry's panel."""
    panel = panel_of(page, entry)
    (summary,) = [
        e for e in page.elements if e.tag == "summary" and e.ancestors[-1] is panel
    ]
    return text_of(page, summary)


def panel_labels(page: Page, level: int) -> list[str]:
    return [
        panel_label(page, entry)
        for entry in entries(page, level)
        if panel_of(page, entry)
    ]


def labelled_panels(page: Page, levels: tuple[int, ...]) -> list[tuple[str, str]]:
    """(label, text held) of the panel of every entry on one of *levels*."""
    panels = []
    for entry in (e for level in levels for e in entries(page, level)):
        panel = panel_of(page, entry)
        if panel:
            label = panel_label(page, entry)
            held = text_of(page, panel).removeprefix(label)
            panels.append((label, held))
    return panels


_OUTCOMES_IN_LABEL = re.compile(r"(\d+) (?:more )?outcomes?\b")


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
    """Titles in the publication list, in reading order."""
    return texts_within(page, ".publication-title")


def ids(page: Page) -> list[str]:
    """Every id the page gives an element, in document order."""
    return [e.attributes["id"] for e in page.elements if "id" in e.attributes]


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


def head_script(page: Page) -> str:
    """The script the browser runs before it paints anything."""
    (block,) = [
        t.content
        for t in page.texts
        if _is_inside(t, "script")
        and _is_inside(t, "head")
        and t.ancestors[-1].attributes.get("type") != "application/ld+json"
    ]
    return block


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
# A string in the script that names a file to fetch.
_SCRIPT_FILE = re.compile(r"""["']([^"'\s]+\.(?:js|mjs|css|woff2?|json))["']""")
# A file of the site itself: under assets/, named from where the page stands.
_OWN_ASSET = re.compile(r"assets/(?!.*\.\.)[\w./-]+")


def fetched(page: Page) -> list[str]:
    """Everything the page can make a browser fetch, carried in the page or not."""
    styles = stylesheet(page)
    targets = [
        e.attributes[name]
        for e in page.elements
        for name in FETCHING_ATTRIBUTES
        if name in e.attributes
    ]
    targets += [
        e.attributes["href"]
        for e in page.elements
        if e.tag == "link" and "href" in e.attributes
    ]
    targets += ["".join(target) for target in _CSS_URL.findall(styles)]
    targets += re.findall(r"@import\s+[\"']([^\"']+)", styles)
    targets += re.findall(r"https?://[^\s\"']+", script(page))
    targets += _SCRIPT_FILE.findall(script(page))
    return targets


def own_assets(page: Page) -> list[str]:
    """The files of its own site the page may fetch, by the address it names."""
    return [target for target in fetched(page) if _OWN_ASSET.fullmatch(target)]


def loads_from_elsewhere(page: Page) -> list[str]:
    """What the browser would fetch from anywhere but the page or its own assets.

    An address is the site's own only when it is relative and stays under
    ``assets/``: a scheme, a host, a leading slash or a ``..`` all leave it.
    """
    carried = [t for t in fetched(page) if not t.startswith("data:")]
    return [target for target in carried if not _OWN_ASSET.fullmatch(target)]
