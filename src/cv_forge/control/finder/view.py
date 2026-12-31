"""What the page shows of the finder, as plain data."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime
from enum import StrEnum

from pydantic import Field

from cv_forge.control.exhibits import Exhibits
from cv_forge.control.finder.find import Find, Standing
from cv_forge.control.finder.finder import Finder
from cv_forge.control.finder.origin import origin_of
from cv_forge.control.finder.reader import Reading
from cv_forge.control.finder.sources import Source
from cv_forge.control.match import closeness
from cv_forge.control.match_view import Json, ask_view, marks_view, works_view
from cv_forge.control.offer import Frozen

_MOST_DISMISSED = 30


class Order(StrEnum):
    WORDS = "words"
    NEWEST = "newest"


class Within(StrEnum):
    """How long ago an offer may have been posted."""

    WEEK = "week"
    FORTNIGHT = "fortnight"
    MONTH = "month"
    ANY = "any"

    def holds(self, day: date, today: date) -> bool:
        most = _DAYS.get(self)
        return most is None or (today - day).days <= most


_DAYS = {Within.WEEK: 7, Within.FORTNIGHT: 14, Within.MONTH: 31}


class Wanted(Frozen):
    """Which part of the shelf the page asks to see."""

    words: str = Field(default="", max_length=80)
    # A company still lists many offers that it posted a year ago.
    within: Within = Within.MONTH
    # Whose offers: the id of a board, or '' for everybody's.
    source: str = ""
    order: Order = Order.WORDS
    # The page stops asking for more at the same number.
    most: int = Field(default=40, ge=1, le=400)


def finds_view(finder: Finder, wanted: Wanted) -> Json:
    """The offers the person has not decided about, and the ones they dismissed."""
    shelf = finder.shelf
    named = [find for find in shelf.finds() if _names(find, wanted.words)]
    undecided = [find for find in named if find.standing is Standing.OPEN]
    today = shelf.today()
    recent = [f for f in undecided if wanted.within.holds(f.since, today)]
    theirs = [f for f in undecided if wanted.source in ("", f.posting.source)]
    found = [f for f in theirs if wanted.within.holds(f.since, today)]
    found.sort(key=lambda find: find.since, reverse=True)
    if wanted.order is Order.WORDS:
        found.sort(key=lambda find: shelf.ranking.score(find.posting.id), reverse=True)
    dismissed = [f for f in named if f.standing is Standing.DISMISSED]
    dismissed = [find for find in dismissed if not is_their_own(find)]
    dismissed.sort(key=decided, reverse=True)
    return {
        "looked": _looked(finder),
        "found": [row(find, finder) for find in found[: wanted.most]],
        "found_in_all": len(found),
        "is_any_decided": any(find.is_decided for find in shelf.finds()),
        # What each choice of the two filters would leave, as the other stands.
        "within": {w: how_many(theirs, w, today) for w in Within},
        "sources": _sources(finder, recent),
        "dismissed": [row(find, finder) for find in dismissed[:_MOST_DISMISSED]],
        "dismissed_in_all": len(dismissed),
    }


def how_many(finds: Iterable[Find], within: Within, today: date) -> int:
    return sum(within.holds(find.since, today) for find in finds)


def is_their_own(find: Find) -> bool:
    """Whether the person got further with it than a look at the list."""
    return find.is_read or find.posting.is_brought


def decided(find: Find) -> datetime:
    return find.decided_at or find.found_at


def closest(find: Find) -> tuple[bool, float, date]:
    """What is still being read comes after what has been."""
    return find.is_read, closeness(find.requirements), find.since


def _names(find: Find, words: str) -> bool:
    posting = find.posting
    named = f"{posting.company} {posting.title} {' '.join(posting.places)}".lower()
    return all(word in named for word in words.lower().split())


def _sources(finder: Finder, finds: list[Find]) -> list[Json]:
    """Every board looked at, with how many of *finds* are on it."""
    count = Counter(find.posting.source for find in finds)
    return [
        {"id": source.id, "company": source.company, "found": count[source.id]}
        for source in sorted(finder.shelf.search.sources, key=_by_company)
    ]


def _looked(finder: Finder) -> Json:
    looked, progress = finder.shelf.looked, finder.lookout.progress
    return {
        "at": looked and looked.at.isoformat(),
        "progress": progress and {"done": progress.done, "of": progress.of},
        "troubles": len(looked.troubles) if looked else 0,
        "boards": len(finder.shelf.search.sources),
    }


def row(find: Find, finder: Finder) -> Json:
    """One offer in a line of the list or a card of the pipeline."""
    posting = find.posting
    place = finder.shelf.search.criteria.place_of(posting)
    return {
        "id": posting.id,
        "title": posting.title or "The offer you added",
        "company": posting.company,
        "place": place,
        "more_places": max(len(posting.places) - 1, 0),
        "pay": posting.pay,
        "origin": origin_of(posting).label,
        "posted_on": posting.posted_on and posting.posted_on.isoformat(),
        "found_on": find.found_at.date().isoformat(),
        "standing": find.standing,
        "desk": find.desk,
        "is_gone": find.gone_at is not None,
        "is_read": find.is_read,
        "is_reworded": find.is_reworded,
        "is_their_own": is_their_own(find),
        "reading": _reading(finder.reader.reading(posting.id)),
        "terms": finder.shelf.ranking.terms(posting.id),
        **marks_view(find.requirements, finder.shelf.catalogue),
    }


def _reading(reading: Reading | None) -> Json | None:
    if reading is None:
        return None
    trouble = reading.trouble
    return {
        "has_begun": reading.has_begun,
        "trouble": trouble and {"why": trouble.why, "detail": trouble.detail},
    }


def find_view(finder: Finder, find_id: str) -> Json:
    """One posting in full, with the match when it was read."""
    find, catalogue = finder.shelf.find(find_id), finder.shelf.catalogue
    exhibits = Exhibits(catalogue)
    return {
        **row(find, finder),
        "whence": origin_of(find.posting).words,
        "places": find.posting.places,
        "url": find.posting.url,
        "text": find.posting.text,
        "asks": [ask_view(r, catalogue, exhibits) for r in find.requirements],
        "works": works_view(find.requirements, exhibits),
    }


def search_view(finder: Finder) -> Json:
    """What is looked for, and how each board did at the last look."""
    search, looked = finder.shelf.search, finder.shelf.looked
    troubles = looked.troubles if looked else {}
    listed = (find for find in finder.shelf.finds() if not find.gone_at)
    count = Counter(find.posting.source for find in listed)
    return {
        **search.criteria.model_dump(mode="json"),
        "focus": search.focus,
        "boards": [
            {
                "id": source.id,
                "company": source.company,
                "found": count[source.id],
                "trouble": troubles.get(source.id, ""),
            }
            for source in sorted(search.sources, key=_by_company)
        ],
    }


def _by_company(source: Source) -> str:
    return source.company.lower()
