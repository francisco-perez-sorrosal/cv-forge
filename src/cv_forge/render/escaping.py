"""Escaping for the formats whose engines read a value as source: LaTeX and Typst.

Each function takes text as the CV data holds it and returns what makes the
engine print that text. The HTML page needs none of them: Jinja escapes what
its templates print.

Pure functions over strings: no paths, no network.
"""

from __future__ import annotations

import re
import string
from collections.abc import Iterator

# --- LaTeX ---

# What prints each character LaTeX reads as syntax. Brackets count: `\item [x]`
# takes them for an optional argument. The table is applied in one pass over
# the text, so a replacement is never escaped a second time.
_LATEX_TEXT_ESCAPES = str.maketrans(
    {
        "\\": r"\textbackslash{}",
        "{": r"\{",
        "}": r"\}",
        "$": r"\$",
        "&": r"\&",
        "#": r"\#",
        "%": r"\%",
        "_": r"\_",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
        "[": "{[}",
        "]": "{]}",
        # Symbols and accents, written the way the font encoding carries them.
        "≈": r"$\simeq$",
        "é": r"\'e",
        "ó": r"\'o",
        "í": r"\'i",
        "ñ": r"\~n",
    }
)

# The target of `\href` is read as a URL, never typeset. hyperref takes the
# backslash off `%`, `#` and `&` again; the other characters TeX would act on
# have no place in a URL and are percent-encoded.
_LATEX_URL_ESCAPES = str.maketrans(
    {
        "%": r"\%",
        "#": r"\#",
        "&": r"\&",
        "\\": r"\%5C",
        "{": r"\%7B",
        "}": r"\%7D",
        "^": r"\%5E",
    }
)


def latex_escape(text: str) -> str:
    """Escape *text* so that LaTeX prints it as written.

    Quotes, backticks and `--` are left alone: LaTeX typesets them as curly
    quotes and a dash, which is what the CV data means by them.
    """
    return text.translate(_LATEX_TEXT_ESCAPES)


def latex_url(url: str) -> str:
    """Escape *url* for the target of an `\\href`."""
    return url.translate(_LATEX_URL_ESCAPES)


# --- Typst ---

# Markup syntax wherever it stands. A slash is syntax only next to another
# character: `//` and `/*` open a comment and `*/` is an error. The first and
# the last character of a value count too, because the template supplies their
# neighbour (`*{{ name }}*`). `-?` is a soft hyphen.
_TYPST_SYNTAX = re.compile(r"[\\#$@<>*_`~\[\]]|\A/|/(?=[/*]|\Z)|-(?=\?)")

# The characters that end a line for Typst.
_TYPST_NEWLINES = "\n\x0b\x0c\r\x85\u2028\u2029"

# A heading, bullet, numbered-item or term marker, or the dot after an item's
# number: syntax only as the first thing on a line, and a template may put any
# value there. The match ends where the backslash goes, before the marker or
# before that dot.
_TYPST_LINE_MARKER = re.compile(
    rf"((?:\A|(?<=[{_TYPST_NEWLINES}]))[ \t]*(?:\d+(?=\.)|(?=[-+/=])))"
    r"(?=(?:=+|.)(?:\s|\Z))"
)

# A URL as Typst delimits an automatic link (`link_prefix` in its lexer): the
# scheme, then these characters and balanced brackets, minus the punctuation
# that closes a sentence.
_TYPST_URL_SCHEME = re.compile(r"https?://")
_TYPST_URL_CHARACTERS = frozenset(
    string.ascii_letters + string.digits + "!#$%&*+,-./:;=?@_~'"
)
_TYPST_URL_BRACKETS = {")": "(", "]": "["}
_TYPST_URL_SENTENCE_END = "!,.:;?'"


def typst_escape(text: str) -> str:
    """Escape *text* so that Typst markup prints it as written.

    Quotes, `--`, `---` and `...` are left alone: Typst typesets them as curly
    quotes, dashes and an ellipsis, which is what the CV data means by them.
    A URL is written as an explicit link, because Typst would read the markup
    a template puts after an automatic one as part of the address.
    """
    pieces: list[str] = []
    position = 0
    for start, end in _typst_urls(text):
        pieces.append(_TYPST_SYNTAX.sub(r"\\\g<0>", text[position:start]))
        pieces.append(f'#link("{typst_string(text[start:end])}");')
        position = end
    pieces.append(_TYPST_SYNTAX.sub(r"\\\g<0>", text[position:]))
    return _TYPST_LINE_MARKER.sub(r"\1\\", "".join(pieces))


def typst_string(text: str) -> str:
    """Escape *text* for the inside of a Typst string literal."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _typst_urls(text: str) -> Iterator[tuple[int, int]]:
    """Spans of the URLs in *text* that Typst would turn into links.

    A URL with an unclosed bracket is not among them: Typst rejects it as an
    automatic link, so it is printed as plain text.
    """
    position = 0
    while scheme := _TYPST_URL_SCHEME.search(text, position):
        position, is_balanced = _typst_url_end(text, scheme.end())
        if is_balanced:
            yield scheme.start(), position


def _typst_url_end(text: str, start: int) -> tuple[int, bool]:
    """Where the URL whose address starts at *start* ends, and if it balances."""
    open_brackets: list[str] = []
    end = start
    for character in text[start:]:
        if character in _TYPST_URL_BRACKETS:
            opener = open_brackets.pop() if open_brackets else None
            if opener != _TYPST_URL_BRACKETS[character]:
                break
        elif character in _TYPST_URL_BRACKETS.values():
            open_brackets.append(character)
        elif character not in _TYPST_URL_CHARACTERS:
            break
        end += 1
    while end > start and text[end - 1] in _TYPST_URL_SENTENCE_END:
        end -= 1
    return end, not open_brackets
