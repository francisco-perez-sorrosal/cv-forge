"""A job offer as a company's board lists it, or as the person brought it."""

from __future__ import annotations

from datetime import date

from cv_forge.control.offer import Frozen

# The source of an offer the person brought.
BROUGHT = "you"


class Posting(Frozen):
    # The board's own name for it: it stays the same while the words change.
    id: str
    source: str
    company: str
    title: str
    places: tuple[str, ...] = ()
    is_remote: bool = False
    url: str = ""
    # Where the person heard of it, in their words, when it has no link.
    heard: str = ""
    pay: str = ""
    posted_on: date | None = None
    text: str

    @property
    def is_brought(self) -> bool:
        return self.source == BROUGHT
