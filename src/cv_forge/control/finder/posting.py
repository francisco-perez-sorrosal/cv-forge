"""A job offer as a company's board lists it."""

from __future__ import annotations

from datetime import date

from cv_forge.control.offer import Frozen


class Posting(Frozen):
    # The board's own name for it: it stays the same while the words change.
    id: str
    source: str
    company: str
    title: str
    places: tuple[str, ...] = ()
    is_remote: bool = False
    url: str = ""
    pay: str = ""
    posted_on: date | None = None
    text: str
