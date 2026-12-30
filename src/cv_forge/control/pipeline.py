"""Every offer the person chose, at the step where it stands.

An offer goes one way: it is found, matched with the CV, given a CV of its
own, sent, and applied to. Up to the match it is a find on the shelf; from
then on it is a desk on the board. The page shows one line of steps, and only
this module knows that there are two kinds of thing on it.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from enum import StrEnum
from typing import Any

from cv_forge.control.board import Board
from cv_forge.control.finder.find import Find, Standing
from cv_forge.control.finder.finder import Finder
from cv_forge.control.finder.origin import Origin, origin_at, origin_of
from cv_forge.control.finder.view import (
    Within,
    closest,
    decided,
    how_many,
    is_their_own,
    row,
)
from cv_forge.control.links import Link, LinkState
from cv_forge.control.match import figure
from cv_forge.control.store import Desk
from cv_forge.control.turns import Turns

type Json = dict[str, Any]


class Step(StrEnum):
    """What there is to do with an offer, in the order it is done."""

    # Kept for a closer look: nobody has read it yet.
    FIND = "find"
    MATCH = "match"
    TAILOR = "tailor"
    SEND = "send"
    # Nothing: the company has it.
    APPLIED = "applied"


def step_of(desk: Desk) -> Step:
    if desk.applied_at:
        return Step.APPLIED
    return Step.SEND if desk.approval else Step.TAILOR


def pipeline_view(board: Board, turns: Turns, finder: Finder) -> Json:
    finds, desks = finder.shelf.finds(), board.desks()
    kept = [find for find in finds if find.standing is Standing.KEPT]
    taken = {find.desk: find for find in finds if find.desk}
    cards = [
        *_cards_of_finds(kept, finder),
        *(desk_card(d, board, turns, taken) for d in desks if not d.archived_at),
    ]
    return {
        "steps": {step: [c for c in cards if c["step"] is step] for step in Step},
        "away": [*_put_away(finds, desks, board, turns, finder, taken)],
        "shelf": _shelf(finder),
        "reading": finder.reader.under_way,
        "working": finder.reader.under_way + turns.under_way,
    }


def _cards_of_finds(kept: list[Find], finder: Finder) -> Iterator[Json]:
    being_read = finder.reader.reading
    matched = [f for f in kept if f.is_read or being_read(f.posting.id)]
    waiting = [f for f in kept if not (f.is_read or being_read(f.posting.id))]
    for find in sorted(waiting, key=decided, reverse=True):
        yield {**row(find, finder), "step": Step.FIND}
    for find in sorted(matched, key=closest, reverse=True):
        yield {**row(find, finder), "step": Step.MATCH}


def desk_card(
    desk: Desk, board: Board, turns: Turns, taken: Mapping[str | None, Find]
) -> Json:
    """An offer with a CV of its own. *taken* says which find each came from."""
    find = taken.get(desk.offer.id)
    posted = find and find.posting.posted_on
    return {
        "id": desk.offer.id,
        "step": step_of(desk),
        "name": desk.offer.name,
        "company": desk.offer.company,
        "title": desk.offer.title or "New offer",
        "place": desk.offer.place,
        "url": desk.offer.url,
        "origin": _origin(desk, find).label,
        "whence": _origin(desk, find).words,
        "posted_on": posted and posted.isoformat(),
        "found_on": desk.offer.added_at.date().isoformat(),
        "is_gone": bool(find and find.gone_at),
        "figure": figure(desk.requirements, board.catalogue),
        "is_read": bool(desk.requirements),
        "working": turns.running(desk.offer.id) is not None,
        "drafted": desk.current > 1,
        "links": [link_view(link) for link in not_withdrawn(desk)],
        "approved_at": desk.approval and desk.approval.at.isoformat(),
        "applied_at": desk.applied_at and desk.applied_at.isoformat(),
        "changed_since_approval": _moved_on(desk),
    }


def _origin(desk: Desk, find: Find | None) -> Origin:
    """An offer from before there was a finder has only its link to tell."""
    if find:
        return origin_of(find.posting)
    return origin_at(desk.offer.url, desk.offer.company)


def _put_away(
    finds: list[Find],
    desks: list[Desk],
    board: Board,
    turns: Turns,
    finder: Finder,
    taken: Mapping[str | None, Find],
) -> Iterator[Json]:
    """What the person got further with than the list, and then let go of."""
    yield from (desk_card(d, board, turns, taken) for d in desks if d.archived_at)
    gone = [f for f in finds if f.standing is Standing.DISMISSED and is_their_own(f)]
    for find in sorted(gone, key=decided, reverse=True):
        yield row(find, finder)


def _shelf(finder: Finder) -> Json:
    """What there is to choose from, before anybody opens the list."""
    looked, today = finder.shelf.looked, finder.shelf.today()
    undecided = [f for f in finder.shelf.finds() if f.standing is Standing.OPEN]
    return {
        "looked_at": looked and looked.at.isoformat(),
        "is_looking": finder.lookout.progress is not None,
        "boards": len(finder.shelf.search.sources),
        "in_a_week": how_many(undecided, Within.WEEK, today),
        "in_a_month": how_many(undecided, Within.MONTH, today),
    }


def not_withdrawn(desk: Desk) -> list[Link]:
    """Links that are up, or may be."""
    return [link for link in desk.links if link.state is not LinkState.WITHDRAWN]


def link_view(link: Link) -> Json:
    return {
        "app": link.app,
        "url": link.url,
        "visibility": link.visibility,
        "state": link.state,
        "trouble": link.trouble,
    }


def _moved_on(desk: Desk) -> bool:
    return desk.approval is not None and desk.approval.revision != desk.current
