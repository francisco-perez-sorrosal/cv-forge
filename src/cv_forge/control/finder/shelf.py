"""Every posting found, and the only way to change what is known of one.

As on the board of offers, a method that cannot do as asked raises `Refused`
with the reason and leaves everything as it was.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, date, datetime

from cv_forge.control.bell import Bell
from cv_forge.control.board import Refused
from cv_forge.control.catalogue import Catalogue
from cv_forge.control.finder.find import Find, Looked, Search, Standing
from cv_forge.control.finder.origin import link_in
from cv_forge.control.finder.posting import BROUGHT, Posting
from cv_forge.control.finder.ranking import Ranking
from cv_forge.control.finder.sources import Listing, Source
from cv_forge.control.finder.vocabulary import Found, Vocabulary
from cv_forge.control.finder.watchlist import WATCHLIST
from cv_forge.control.match import in_order, misreadings
from cv_forge.control.offer import Requirement
from cv_forge.control.store import Store

_LONGEST_HEARD = 80
_TAKEN = "You are writing a CV for this offer: go on with it there."


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Shelf:
    def __init__(
        self,
        store: Store,
        catalogue: Catalogue,
        bell: Bell,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.catalogue = catalogue
        self.version = 0
        self.search = store.note(Search) or Search(sources=WATCHLIST)
        self.looked = store.note(Looked)
        self.ranking = Ranking()
        self._store = store
        self._bell = bell
        self._now = now
        self._finds = {find.posting.id: find for find in store.finds()}

    def finds(self) -> list[Find]:
        return list(self._finds.values())

    def find(self, find_id: str) -> Find:
        find = self._finds.get(find_id)
        if find is None:
            raise Refused("This offer is not on its company's board any more.")
        return find

    def vocabulary(self) -> Vocabulary:
        """The words that put the offers in order, as the search has them now."""
        about = self.catalogue
        return Vocabulary(about.resume, about.overlay, self.search.focus)

    def today(self) -> date:
        return self._now().date()

    # --- What to look for ---

    def change_search(self, search: Search) -> None:
        """Look for something else. What no longer fits goes at once."""
        self._store.save_note(search)
        self.search = search
        self._drop(f for f in self.finds() if not self._is_looked_for(f.posting))
        self._changed()

    # --- What a look brings ---

    def receive(
        self, source: Source, listing: Listing, found: Mapping[str, Found]
    ) -> None:
        """Bring the shelf up to what the board of *source* lists now."""
        wanted = {posting.id for posting in listing.postings}
        before = [f for f in self.finds() if f.posting.source == source.id]
        with self._store.together():
            for posting in listing.postings:
                self._shelve(posting)
            for find in before:
                if find.posting.id not in listing.ids and find.is_decided:
                    self._save(find, gone_at=find.gone_at or self._now())
            self._drop(find for find in before if find.posting.id not in wanted)
        self.ranking.learn(found)
        self._changed()

    def _shelve(self, posting: Posting) -> None:
        known = self._finds.get(posting.id)
        if known is None:
            find = Find(posting=posting, found_at=self._now())
            self._store.save_find(find)
            self._finds[posting.id] = find
        elif known.posting != posting or known.gone_at:
            said = misreadings(posting.text, known.requirements, self.catalogue)
            # A reading holds while the offer still says what it quotes.
            holds = posting.text == known.posting.text or not any(said)
            kept = known.requirements if holds else ()
            self._save(
                known,
                posting=posting,
                gone_at=None,
                requirements=kept,
                is_reworded=known.is_reworded or not holds,
            )

    def end_look(self, oldest: datetime | None, troubles: Mapping[str, str]) -> None:
        """Note how a look went. *oldest* is None when no board answered.

        Such a look does not count as one, so that the next is soon due.
        """
        before = self.looked.at if self.looked else self._now()
        self.looked = Looked(at=oldest or before, troubles=troubles)
        self._store.save_note(self.looked)
        self._changed()

    def learn(self, found: Mapping[str, Found]) -> None:
        """What each posting shares with the CV, found out elsewhere."""
        self.ranking.learn({i: f for i, f in found.items() if i in self._finds})
        self._changed()

    # --- What the person and the agent make of one ---

    def put(self, find_id: str, standing: Standing) -> None:
        find = self.find(find_id)
        if Standing.TAKEN in (standing, find.standing):
            raise Refused(_TAKEN)
        if standing is Standing.OPEN and find.gone_at:
            raise Refused("The company has taken this offer off its board.")
        if standing is Standing.OPEN and (find.is_read or find.posting.is_brought):
            raise Refused("This offer is one of yours already.")
        self._save(find, standing=standing, decided_at=self._now())
        self._changed()

    def keep(self, find_ids: Iterable[str]) -> None:
        """Make these the person's own, all of them or none."""
        finds = [self.find(find_id) for find_id in find_ids]
        if any(find.standing is Standing.TAKEN for find in finds):
            raise Refused(_TAKEN)
        with self._store.together():
            for find in finds:
                if find.standing is not Standing.KEPT:
                    self._save(find, standing=Standing.KEPT, decided_at=self._now())
        self._changed()

    def bring(self, text: str, whence: str = "") -> Find:
        """Take in an offer the person has, with its link or who told of it."""
        text, whence = text.strip(), whence.strip()
        if not text:
            raise Refused("Paste the text of the offer first.")
        link = link_in(whence)
        if not link and len(whence) > _LONGEST_HEARD:
            raise Refused("Say in a few words where it comes from, or give its link.")
        posting = Posting(
            id=f"{BROUGHT}:{secrets.token_hex(4)}",
            source=BROUGHT,
            company="",
            title="",
            url=link,
            heard="" if link else whence,
            text=text,
        )
        now = self._now()
        find = Find(
            posting=posting, found_at=now, standing=Standing.KEPT, decided_at=now
        )
        self._store.save_find(find)
        self._finds[posting.id] = find
        self._changed()
        return find

    def _is_looked_for(self, posting: Posting) -> bool:
        boards = {source.id for source in self.search.sources}
        return posting.source in boards and self.search.criteria.wants(posting)

    def record(
        self,
        find_id: str,
        requirements: tuple[Requirement, ...],
        naming: Mapping[str, object] | None = None,
    ) -> None:
        """Keep what the offer asks for. Each quote must be its own words.

        *naming* is what an offer the person brought is called: only its text says.
        """
        find = self.find(find_id)
        if wrong := [*misreadings(find.posting.text, requirements, self.catalogue)]:
            raise Refused("; ".join(wrong))
        posting = find.posting.model_copy(update=dict(naming or {}))
        asked = in_order(requirements)
        self._save(find, posting=posting, requirements=asked, is_reworded=False)
        self._changed()

    def take(self, find_id: str, desk_id: str) -> None:
        self._save(self.find(find_id), standing=Standing.TAKEN, desk=desk_id)
        self._changed()

    # --- Writing ---

    def _save(self, find: Find, **changes: object) -> None:
        # Built anew rather than copied, so that its rules are checked.
        changed = Find.model_validate({**dict(find), **changes})
        self._store.save_find(changed)
        self._finds[find.posting.id] = changed

    def _drop(self, finds: Iterable[Find]) -> None:
        """Forget postings, but never one the person decided about."""
        ids = [find.posting.id for find in finds if not find.is_decided]
        for find_id in ids:
            self._store.drop_find(find_id)
            del self._finds[find_id]
        self.ranking.forget(ids)

    def _changed(self) -> None:
        self.version += 1
        self._bell.ring()
