"""Where a sentence of the CV ends: one answer for every page and every pick."""

from __future__ import annotations

import re

# A capital after one of these goes on with the sentence: "Prof. Sara", "e.g. JBoss".
_ABBREVIATIONS = ("Prof.", "Dr.", "e.g.", "i.e.", "vs.", "cf.")
_BREAK = re.compile(
    "".join(rf"(?<!\b{re.escape(short)})" for short in _ABBREVIATIONS)
    + r"(?<=[.!?])\s+(?=[A-Z])"
)


def sentences_of(text: str) -> list[str]:
    """The sentences of *text*, each with its closing mark."""
    return [sentence for sentence in _BREAK.split(text.strip()) if sentence]
