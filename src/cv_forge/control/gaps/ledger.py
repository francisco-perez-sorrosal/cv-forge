"""Every gap of the matched offers under its topic, and the only way to change one.

Gaps are not kept: they are read from the offers each time, so one that was
closed, or whose offer was put away, is gone at once. What is kept is which of
them are the same, and what the person means to do about each.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from cv_forge.control.bell import Bell
from cv_forge.control.board import Board, Refused
from cv_forge.control.finder.find import Find, Standing
from cv_forge.control.finder.shelf import Shelf
from cv_forge.control.gaps.topic import Answer, Point, Topic, Topics, topic_id
from cv_forge.control.offer import Coverage, Requirement
from cv_forge.control.store import Desk, Store


@dataclass(frozen=True, slots=True)
class Matched:
    """An offer that was read, whether it has a CV of its own or not."""

    # That of the find: it stays the same when the offer gets a CV.
    id: str
    # What its sheet is found under: its desk, once it has one.
    address: str
    title: str
    company: str
    requirements: tuple[Requirement, ...]


class Ledger:
    def __init__(self, store: Store, board: Board, shelf: Shelf, bell: Bell) -> None:
        self.catalogue = board.catalogue
        self.version = 0
        self._store = store
        self._board = board
        self._shelf = shelf
        self._bell = bell
        self._topics = (store.note(Topics) or Topics()).topics

    # --- Reading ---

    @property
    def state(self) -> tuple[int, int, int]:
        """Moves on whenever a gap may have come, gone or changed its topic."""
        return self._board.version, self._shelf.version, self.version

    def matched(self) -> list[Matched]:
        """The offers that were read and not put away."""
        desks = {desk.offer.id: desk for desk in self._board.desks()}
        found = (_matched(f, desks.get(f.desk or "")) for f in self._shelf.finds())
        return [offer for offer in found if offer]

    def gaps(self) -> dict[Point, Requirement]:
        """Every point that the CV data does not show, or shows in part."""
        return {
            Point(offer=offer.id, quote=asked.quote): asked
            for offer in self.matched()
            for asked in offer.requirements
            if asked.coverage is not Coverage.YES
        }

    def topics(self) -> list[Topic]:
        """Every gap under one topic. One nobody grouped goes by its own name."""
        gaps = self.gaps()
        topics = {topic.id: topic for topic in _still_open(self._topics, gaps)}
        for point, asked in self.ungrouped().items():
            name = asked.area
            topic = topics.get(topic_id(name)) or Topic(name=name)
            topics[topic.id] = _with(topic, (point,))
        return [topic for topic in topics.values() if topic.points]

    def ungrouped(self, *, anew: bool = False) -> dict[Point, Requirement]:
        """The gaps to find a topic for. *anew*: all but those of an answered one."""
        placed = {point for topic in self.standing(anew=anew) for point in topic.points}
        return {p: asked for p, asked in self.gaps().items() if p not in placed}

    def standing(self, *, anew: bool = False) -> list[Topic]:
        """The topics that stay when gaps are grouped, or grouped *anew*."""
        return [topic for topic in self._topics if topic.answer or not anew]

    def topic(self, name: str) -> Topic:
        for topic in self.topics():
            if topic.id == topic_id(name):
                return topic
        raise Refused("No offer of yours asks for this any more.")

    # --- Changing ---

    def answer(self, name: str, answer: Answer | None) -> None:
        """Keep what the person means to do about a gap, or forget it."""
        topic = self.topic(name).model_copy(update={"answer": answer})
        others = (t for t in self._topics if t.id != topic.id)
        self._keep((*others, topic))

    def group(
        self, groups: Mapping[str, Sequence[Point]], *, anew: bool = False
    ) -> None:
        """Put gaps under the topics of these names, which may be known ones.

        *anew* takes apart what was grouped before, but never what was answered.
        A gap that was answered in the meantime stays where it is, and what is the
        same as it comes to it.
        """
        topics = {topic.id: topic for topic in self.standing(anew=anew)}
        placed = {point: t.id for t in topics.values() for point in t.points}
        for name, points in groups.items():
            known = (topic_id(name), *(placed[p] for p in points if p in placed))
            topic = next((topics[i] for i in known if i in topics), Topic(name=name))
            topics[topic.id] = _with(topic, (p for p in points if p not in placed))
        self._keep(topics.values())

    def _keep(self, topics: Iterable[Topic]) -> None:
        still_open = _still_open(topics, self.gaps())
        # An answer outlives its gaps: the next offer may ask for it again.
        kept = tuple(topic for topic in still_open if topic.points or topic.answer)
        self._store.save_note(Topics(topics=kept))
        self._topics = kept
        self.version += 1
        self._bell.ring()


def _matched(find: Find, desk: Desk | None) -> Matched | None:
    """*find* with the reading that counts: that of its desk, once it has one."""
    posting = find.posting
    if desk is None:
        if find.is_read and find.standing is Standing.KEPT:
            name, company, read = posting.title, posting.company, find.requirements
            return Matched(posting.id, posting.id, name, company, read)
    elif desk.requirements and not desk.archived_at:
        offer, read = desk.offer, desk.requirements
        return Matched(posting.id, offer.id, offer.title, offer.company, read)
    return None


def _still_open(topics: Iterable[Topic], gaps: Mapping[Point, object]) -> list[Topic]:
    return [
        topic.model_copy(update={"points": tuple(p for p in topic.points if p in gaps)})
        for topic in topics
    ]


def _with(topic: Topic, points: Iterable[Point]) -> Topic:
    return topic.model_copy(update={"points": (*topic.points, *points)})
