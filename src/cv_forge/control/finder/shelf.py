"""Every posting found, and the only way to change what is known of one.

As on the board of offers, a method that cannot do as asked raises `Refused`
with the reason and leaves everything as it was.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime

from cv_forge.control.bell import Bell
from cv_forge.control.board import Refused
from cv_forge.control.catalogue import Catalogue
from cv_forge.control.finder.find import Find, Looked, Search, Standing
from cv_forge.control.finder.posting import Posting
from cv_forge.control.finder.ranking import Ranking
from cv_forge.control.finder.sources import Listing, Source
from cv_forge.control.finder.vocabulary import Found, Vocabulary
from cv_forge.control.finder.watchlist import WATCHLIST
from cv_forge.control.match import in_order, misreadings
from cv_forge.control.offer import Requirement
from cv_forge.control.store import Store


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
        # Being read: these stay even if their board drops them meanwhile.
        self._held: set[str] = set()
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
                if find.posting.id not in listing.ids and self._stays(find):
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
            self._save(known, posting=posting, gone_at=None, requirements=kept)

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
            raise Refused("This offer is on your board: go on with it there.")
        if standing is Standing.OPEN and find.gone_at and not find.is_read:
            raise Refused("The company has taken this offer off its board.")
        self._save(find, standing=standing, decided_at=self._now())
        self._changed()

    def hold(self, find_id: str) -> None:
        """Keep an offer while it is read, whatever its board does."""
        self._held.add(self.find(find_id).posting.id)

    def release(self, find_id: str) -> None:
        self._held.discard(find_id)
        find = self._finds.get(find_id)
        if find and (find.gone_at or not self._is_looked_for(find.posting)):
            self._drop([find])
            self._changed()

    def _is_looked_for(self, posting: Posting) -> bool:
        boards = {source.id for source in self.search.sources}
        return posting.source in boards and self.search.criteria.wants(posting)

    def record(self, find_id: str, requirements: tuple[Requirement, ...]) -> None:
        """Keep what the offer asks for. Each quote must be its own words."""
        find = self.find(find_id)
        if wrong := [*misreadings(find.posting.text, requirements, self.catalogue)]:
            raise Refused("; ".join(wrong))
        self._save(find, requirements=in_order(requirements))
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
        """Forget postings, but never one that somebody worked on."""
        ids = [find.posting.id for find in finds if not self._stays(find)]
        for find_id in ids:
            self._store.drop_find(find_id)
            del self._finds[find_id]
        self.ranking.forget(ids)

    def _stays(self, find: Find) -> bool:
        return find.is_kept or find.posting.id in self._held

    def _changed(self) -> None:
        self.version += 1
        self._bell.ring()
