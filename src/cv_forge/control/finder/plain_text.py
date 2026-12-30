"""What a posting says, without its markup.

The result is only ever shown and sent as plain text, so nothing here has to
keep a hostile page out: whatever is taken for a tag is dropped.
"""

from __future__ import annotations

import re
from html import unescape

_UNSEEN = re.compile(
    r"<!--.*?-->|<(script|style|template)\b.*?</\1\s*>", re.DOTALL | re.IGNORECASE
)
_TAG = re.compile(r"\s*<(/?)([a-zA-Z][a-zA-Z0-9]*)\b[^>]*>")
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
    source = _UNSEEN.sub("", html).replace("\n", " ")
    text = _SPACES.sub(" ", unescape(_TAG.sub(_instead, source)))
    text = _AROUND_BREAKS.sub("\n", text)
    return _GAPS.sub("\n\n", _LONE_DASHES.sub(_ITEM, text)).strip()


def _instead(tag: re.Match[str]) -> str:
    name = tag[2].lower()
    if name == "li":
        return "" if tag[1] else _ITEM
    if name in _BLOCKS:
        return "\n"
    # A word may go on across a tag that only changes its looks.
    return " " if tag[0][0].isspace() else ""
