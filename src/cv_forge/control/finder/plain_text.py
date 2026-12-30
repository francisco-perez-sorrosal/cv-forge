"""What a posting says, without its markup.

The result is only ever shown and sent as plain text, so nothing here has to
keep a hostile page out: whatever is taken for a tag is dropped.
"""

from __future__ import annotations

import re
from html import unescape

# Strangers write these pages: every pattern takes time in step with the length.
LONGEST_HTML = 400_000
_BLANK = re.compile(r"\s+")
_UNSEEN = re.compile(r"<(?:(!--)|(script|style|template)\b)", re.IGNORECASE)
_TAG = re.compile(r" ?<(/?)([a-zA-Z][a-zA-Z0-9]*)\b[^<>]*>")
_BLOCKS = frozenset(
    "address article blockquote br div dl dt h1 h2 h3 h4 h5 h6 hr ol p pre section "
    "table tr ul".split()
)
_ITEM = "\n- "
_SPACES = re.compile(r"[ \t\r\f\v\xa0]{2,}|[\t\r\f\v\xa0]")
_AROUND_BREAKS = re.compile(r" ?\n ?")
_GAPS = re.compile(r"\n{3,}")
_LONE_DASHES = re.compile(r"\n-\s*\n+(?=\S)(?!-)")


def text_of(html: str) -> str:
    # A break in the source is a space to a reader; the breaks come from tags.
    source = _seen(_BLANK.sub(" ", html[:LONGEST_HTML]))
    text = _SPACES.sub(" ", unescape(_TAG.sub(_instead, source)))
    text = _GAPS.sub("\n\n", _AROUND_BREAKS.sub("\n", text))
    return _GAPS.sub("\n\n", _LONE_DASHES.sub(_ITEM, text)).strip()


def _seen(html: str) -> str:
    """Without comments and scripts. One that never ends is left as it is."""
    kept, at, endless = [], 0, set()
    for opening in _UNSEEN.finditer(html):
        kind = (opening[1] or opening[2]).lower()
        if opening.start() < at or kind in endless:
            continue
        end = "-->" if kind == "!--" else rf"</{kind} ?>"
        closing = re.compile(end, re.IGNORECASE).search(html, opening.end())
        if closing is None:
            endless.add(kind)
            continue
        kept.append(html[at : opening.start()])
        at = closing.end()
    return "".join((*kept, html[at:]))


def _instead(tag: re.Match[str]) -> str:
    name = tag[2].lower()
    if name == "li":
        return "" if tag[1] else _ITEM
    if name in _BLOCKS:
        return "\n"
    # A word may go on across a tag that only changes its looks.
    return " " if tag[0][0].isspace() else ""
