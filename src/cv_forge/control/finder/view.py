"""What the page shows of the finder, as plain data."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field

from cv_forge.control.exhibits import Exhibits
from cv_forge.control.finder.find import Find, Standing
from cv_forge.control.finder.finder import Finder
from cv_forge.control.finder.reader import Reading
from cv_forge.control.match import closeness
from cv_forge.control.match_view import ask_view, marks_view, works_view
from cv_forge.control.offer import Frozen

type Json = dict[str, Any]
_MOST_DISMISSED = 30


class Order(StrEnum):
    WORDS = "words"
    NEWEST = "newest"


class Wanted(Frozen):
    """Which part of the shelf the page asks to see."""

    words: str = Field(default="", max_length=80)
    order: Order = Order.WORDS
    # The page stops asking for more at the same number.
    most: int = Field(default=40, ge=1, le=400)


def waiting_for_you(finder: Finder) -> int:
    """How many offers were read and wait for the person to decide."""
    return sum(f.is_read and f.standing is Standing.OPEN for f in finder.shelf.finds())


def finds_view(finder: Finder, wanted: Wanted) -> Json:
    shelf, reader = finder.shelf, finder.reader
    named = [find for find in shelf.finds() if _names(find, wanted.words)]
    by_standing = {
        standing: [find for find in named if find.standing is standing]
        for standing in Standing
    }
    in_view = by_standing[Standing.OPEN]
    read = [find for find in in_view if find.is_read or reader.reading(_id(find))]
    being = {_id(find) for find in read}
    unread = [find for find in in_view if _id(find) not in being and not find.gone_at]
    unread.sort(key=_newest, reverse=True)
    if wanted.order is Order.WORDS:
        unread.sort(key=lambda find: shelf.ranking.score(_id(find)), reverse=True)
    dismissed = sorted(by_standing[Standing.DISMISSED], key=_decided, reverse=True)

    def rows(finds: list[Find]) -> list[Json]:
        return [_row(find, finder) for find in finds]

    return {
        "looked": _looked(finder),
        "reading": reader.under_way,
        "read": rows(sorted(read, key=_closest, reverse=True)),
        "later": rows(sorted(by_standing[Standing.LATER], key=_closest, reverse=True)),
        "found": rows(unread[: wanted.most]),
        "found_in_all": len(unread),
        "dismissed": rows(dismissed[:_MOST_DISMISSED]),
        "dismissed_in_all": len(dismissed),
    }


def _id(find: Find) -> str:
    return find.posting.id


def _names(find: Find, words: str) -> bool:
    posting = find.posting
    named = f"{posting.company} {posting.title} {' '.join(posting.places)}".lower()
    return all(word in named for word in words.lower().split())


def _newest(find: Find) -> str:
    return (find.posting.posted_on or find.found_at.date()).isoformat()


def _decided(find: Find) -> datetime:
    return find.decided_at or find.found_at


def _closest(find: Find) -> tuple[bool, float, str]:
    """What is still being read comes after what has been."""
    return find.is_read, closeness(find.requirements), _newest(find)


def _looked(finder: Finder) -> Json:
    looked, progress = finder.shelf.looked, finder.lookout.progress
    return {
        "at": looked and looked.at.isoformat(),
        "progress": progress and {"done": progress.done, "of": progress.of},
        "troubles": len(looked.troubles) if looked else 0,
        "boards": len(finder.shelf.search.sources),
    }


def _row(find: Find, finder: Finder) -> Json:
    posting = find.posting
    place = finder.shelf.search.criteria.place_of(posting)
    return {
        "id": posting.id,
        "title": posting.title,
        "company": posting.company,
        "place": place,
        "more_places": max(len(posting.places) - 1, 0),
        "pay": posting.pay,
        "posted_on": posting.posted_on and posting.posted_on.isoformat(),
        "standing": find.standing,
        "desk": find.desk,
        "is_gone": find.gone_at is not None,
        "is_read": find.is_read,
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
        **_row(find, finder),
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
    count: Callable[[str], int] = [
        find.posting.source for find in finder.shelf.finds() if not find.gone_at
    ].count
    return {
        **search.criteria.model_dump(mode="json"),
        "focus": search.focus,
        "boards": [
            {
                "id": source.id,
                "company": source.company,
                "found": count(source.id),
                "trouble": troubles.get(source.id, ""),
            }
            for source in sorted(search.sources, key=lambda s: s.company.lower())
        ],
    }
