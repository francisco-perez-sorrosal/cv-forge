"""Every offer being worked on, and the only way to change one.

The person and the agent go through the same methods, so what one may not do
the other may not either. A method that changes something checks first, writes
once and rings the bell; one that cannot do as asked raises `Refused` with the
reason and leaves everything as it was.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from cv_forge.control.bell import Bell
from cv_forge.control.catalogue import Catalogue
from cv_forge.control.conversation import (
    Author,
    Changed,
    HandOver,
    Message,
    Offered,
    ReadTheOffer,
)
from cv_forge.control.files import ApprovedFiles
from cv_forge.control.links import Link
from cv_forge.control.offer import (
    MOST_DECISIVE,
    Offer,
    Requirement,
    is_quoted,
)
from cv_forge.control.press import Outcome, Press, Unprintable
from cv_forge.control.store import Approval, Desk, Revision, Store
from cv_forge.control.tailored import (
    Edit,
    TailoredCv,
    printed,
    problems,
    public_cv,
)


class Refused(Exception):  # noqa: N818 - it is an answer, not a failure
    """Why something is not done, in words for whoever asked."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Board:
    def __init__(
        self,
        store: Store,
        catalogue: Catalogue,
        files: ApprovedFiles,
        bell: Bell,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.catalogue = catalogue
        self.files = files
        self.press = Press(when_made=self._changed)
        self.version = 0
        self._store = store
        self._bell = bell
        self._now = now

    # --- Reading ---

    def desks(self) -> list[Desk]:
        return self._store.desks()

    def desk(self, desk_id: str) -> Desk:
        desk = self._store.desk(desk_id)
        if desk is None:
            raise Refused("This offer is not on the board any more.")
        return desk

    def revision(self, desk_id: str, number: int) -> Revision:
        return self._store.revision(desk_id, number)

    def cv(self, desk_id: str) -> TailoredCv:
        return self._store.revision(desk_id, self.desk(desk_id).current).cv

    def messages(self, desk_id: str) -> list[Message]:
        return self._store.messages(desk_id)

    # --- Offers ---

    def add_offer(self, text: str, url: str = "") -> Desk:
        if not text.strip():
            raise Refused("Paste the text of the offer first.")
        if url and not url.startswith(("https://", "http://")):
            raise Refused("The link must start with https://")
        now = self._now()
        offer = Offer(id=secrets.token_hex(4), text=text.strip(), url=url, added_at=now)
        desk = Desk(offer=offer)
        with self._store.together():
            self._store.save_desk(desk)
            start = public_cv(self.catalogue)
            self._store.add_revision(offer.id, start, Author.YOU, now, parent=None)
        self._changed()
        return desk

    def read_offer(
        self,
        desk_id: str,
        requirements: tuple[Requirement, ...],
        *,
        company: str,
        title: str,
        place: str,
    ) -> None:
        """Keep what the offer asks for. Each quote must be its own words."""
        desk = self.desk(desk_id)
        if wrong := [
            *self._misread(desk.offer, requirements),
            *_lost(desk, requirements),
        ]:
            raise Refused("; ".join(wrong))
        naming = {"company": company, "title": title, "place": place}
        read = desk.model_copy(
            update={
                "offer": desk.offer.model_copy(update=naming),
                "requirements": requirements,
            }
        )
        with self._store.together():
            self._store.save_desk(read)
            self._store.add_message(desk_id, ReadTheOffer())
        self._changed()

    def _misread(
        self, offer: Offer, requirements: tuple[Requirement, ...]
    ) -> Iterable[str]:
        quotes = [requirement.quote for requirement in requirements]
        for requirement in requirements:
            if not is_quoted(requirement.quote, offer.text):
                yield f'the offer does not say "{requirement.quote}"'
            if quotes.count(requirement.quote) > 1:
                yield f'"{requirement.quote}" is listed twice'
            for source in requirement.evidence:
                if self.catalogue.saying(source) is None:
                    yield f'the CV data has no statement or fact "{source}"'

    def decide(self, desk_id: str, quotes: tuple[str, ...]) -> None:
        """Mark the requirements that decide the job."""
        desk = self.desk(desk_id)
        if len(set(quotes)) > MOST_DECISIVE:
            raise Refused(f"Mark {MOST_DECISIVE} at most: unmark one first.")
        self._save(desk, decisive=self._asked(desk, quotes))

    def settle(self, desk_id: str, quote: str, *, settled: bool) -> None:
        """Say that a requirement needs no more thought, or that it does."""
        desk = self.desk(desk_id)
        others = tuple(q for q in desk.settled if q != quote)
        quotes = (*others, quote) if settled else others
        self._save(desk, settled=self._asked(desk, quotes))

    def _asked(self, desk: Desk, quotes: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(r.quote for r in desk.requirements if r.quote in quotes)

    def archive(self, desk_id: str, *, archived: bool) -> None:
        at = self._now() if archived else None
        self._save(self.desk(desk_id), archived_at=at)

    # --- The CV ---

    def change(
        self,
        desk_id: str,
        edit: Edit,
        by: Author,
        *,
        on: int,
        because: str = "",
    ) -> Revision | None:
        """Write a new version from version *on*; None when nothing differs."""
        before, after = self.cv(desk_id), self.draft(desk_id, edit, on=on)
        if after == before:
            return None
        desk = self.desk(desk_id)
        with self._store.together():
            revision = self._store.add_revision(
                desk_id, after, by, self._now(), parent=on
            )
            self._store.save_desk(
                desk.model_copy(
                    update={
                        "current": revision.number,
                        "undone": (),
                        "vouched": desk.vouched | _typed(before, after, by),
                    }
                )
            )
            self._store.add_message(
                desk_id, Changed(by=by, revision=revision.number, because=because)
            )
        self._changed()
        return revision

    def draft(self, desk_id: str, edit: Edit, *, on: int) -> TailoredCv:
        """What *edit* makes of version *on*, checked but not written."""
        self._desk_at(desk_id, on)
        before = self.revision(desk_id, on).cv
        after = edit.applied_to(before)
        known = problems(before, self.catalogue)
        added = [p for p in problems(after, self.catalogue) if p not in known]
        if added:
            raise Refused("; ".join(added))
        return after

    def undo(self, desk_id: str, *, on: int) -> None:
        desk = self._desk_at(desk_id, on)
        parent = self.revision(desk_id, desk.current).parent
        if parent is None:
            raise Refused("This is the first version.")
        self._save(desk, current=parent, undone=(*desk.undone, desk.current))

    def redo(self, desk_id: str, *, on: int) -> None:
        desk = self._desk_at(desk_id, on)
        if not desk.undone:
            raise Refused("There is nothing to do again.")
        self._save(desk, current=desk.undone[-1], undone=desk.undone[:-1])

    def _desk_at(self, desk_id: str, version: int) -> Desk:
        """The desk, if *version* is still the one whoever asks is looking at."""
        desk = self.desk(desk_id)
        if version != desk.current:
            raise Refused("The CV changed in the meantime. Look at it and try again.")
        return desk

    def lineage(self, desk: Desk) -> frozenset[int]:
        """The versions the current one was made from, itself included."""
        line, number = set(), desk.current
        while number is not None:
            line.add(number)
            number = self.revision(desk.offer.id, number).parent
        return frozenset(line)

    # --- Paper ---

    def peek_proof(self, cv: TailoredCv) -> Outcome | None:
        """How *cv* prints, or None while that is being found out."""
        if wrong := self._unprintable(cv):
            return wrong
        return self.press.peek(printed(cv, self.catalogue), cv.layout)

    async def proof(self, cv: TailoredCv) -> Outcome:
        if wrong := self._unprintable(cv):
            return wrong
        return await self.press.proof(printed(cv, self.catalogue), cv.layout)

    async def try_proof_again(self, desk_id: str) -> None:
        """After the person installed a program that was missing, say."""
        await self.proof(self.cv(desk_id))
        self._changed()

    def _unprintable(self, cv: TailoredCv) -> Unprintable | None:
        wrong = problems(cv, self.catalogue)
        if not wrong:
            return None
        return Unprintable("The CV data changed since: " + "; ".join(wrong))

    # --- Finishing ---

    def vouch(self, desk_id: str, sentence: str, *, vouched: bool) -> None:
        """Take responsibility for a sentence of the summary, word for word."""
        desk = self.desk(desk_id)
        texts = desk.vouched | {sentence} if vouched else desk.vouched - {sentence}
        self._save(desk, vouched=texts)

    def unvouched(self, desk: Desk, cv: TailoredCv) -> list[str]:
        """Sentences that are neither in the public CV nor vouched for."""
        known = desk.vouched | self.catalogue.public_sentences
        return [s.text for s in cv.summary if s.text not in known]

    async def approve(self, desk_id: str, revision: int) -> None:
        """Freeze a version, with its files and the offer as it was."""
        desk = self.desk(desk_id)
        if revision != desk.current:
            raise Refused("The CV changed in the meantime. Read it once more.")
        cv = self.cv(desk_id)
        if waiting := self.unvouched(desk, cv):
            raise Refused(f"{len(waiting)} sentences of the summary wait for you.")
        made = await self.proof(cv)
        if isinstance(made, Unprintable):
            raise Refused(made.reason)
        content = printed(cv, self.catalogue)
        folder = self.files.keep(
            desk_id, revision, content, made.typeset, desk.offer.text
        )
        # Read again: the typesetting took time, and the desk may have moved on.
        approval = Approval(revision=revision, at=self._now(), folder=folder)
        self._save(self.desk(desk_id), approval=approval)

    def mark_applied(self, desk_id: str, *, applied: bool) -> None:
        desk = self.desk(desk_id)
        if applied and desk.approval is None:
            raise Refused("Approve a version first, so there is a record of it.")
        at, sent = (self._now(), desk.approval) if applied else (None, None)
        self._save(desk, applied_at=at, sent=sent)

    def save_link(self, desk_id: str, link: Link) -> None:
        self._store.save_desk(self.desk(desk_id).with_link(link))
        self._changed()

    # --- The conversation ---

    def offer_hand_over(self, desk_id: str, way: HandOver) -> None:
        self.add_message(desk_id, Offered(way=way))

    def add_message(self, desk_id: str, message: Message) -> None:
        self._store.add_message(desk_id, message)
        self._changed()

    def remember_session(self, desk_id: str, session: str | None) -> None:
        self._save(self.desk(desk_id), session=session)

    # --- Writing ---

    def _save(self, desk: Desk, **changes: object) -> None:
        self._store.save_desk(desk.model_copy(update=changes))
        self._changed()

    def _changed(self) -> None:
        self.version += 1
        self._bell.ring()


def _lost(desk: Desk, requirements: tuple[Requirement, ...]) -> Iterable[str]:
    """Marks of the person that a new reading would drop with their quotes."""
    quotes = {requirement.quote for requirement in requirements}
    for marked in dict.fromkeys((*desk.decisive, *desk.settled)):
        if marked not in quotes:
            yield f'the person marked "{marked}": keep that quote as it is'


def _typed(before: TailoredCv, after: TailoredCv, by: Author) -> frozenset[str]:
    """Sentences the person wrote in this edit: those need no second look."""
    if by is not Author.YOU:
        return frozenset()
    old = {sentence.text for sentence in before.summary}
    return frozenset(s.text for s in after.summary if s.text not in old)
