"""The finder as one thing: the shelf, who fills it and who reads from it."""

from __future__ import annotations

from dataclasses import dataclass

from cv_forge.control.board import Board, Refused
from cv_forge.control.finder.find import Search
from cv_forge.control.finder.lookout import EVERY, Lookout
from cv_forge.control.finder.reader import Reader
from cv_forge.control.finder.shelf import Shelf
from cv_forge.control.finder.sources import Source, UnreadableError
from cv_forge.control.match import misreadings
from cv_forge.control.turns import Turns


@dataclass(frozen=True, slots=True)
class Finder:
    shelf: Shelf
    lookout: Lookout
    reader: Reader
    board: Board
    turns: Turns

    @property
    def version(self) -> int:
        """Moves on with every change of any part."""
        return self.shelf.version + self.lookout.version + self.reader.version

    async def change_search(self, search: Search) -> None:
        """Look for something else, in the answers the boards gave today."""
        words = search.focus != self.shelf.search.focus
        self.shelf.change_search(search)
        if words:
            await self.lookout.put_in_order()
        if self.shelf.looked or self.lookout.progress:
            self.lookout.look(no_older_than=EVERY)

    async def add_board(self, source: Source) -> None:
        if source.id.lower() in (s.id.lower() for s in self.shelf.search.sources):
            raise Refused(f"{source.company} is on the list already.")
        try:
            await self.lookout.check(source)
        except UnreadableError as error:
            raise Refused(f"{source.company}: {error}.") from error
        now = self.shelf.search
        await self.change_search(_with(now, (*now.sources, source)))

    async def remove_board(self, source_id: str) -> None:
        now = self.shelf.search
        left = tuple(source for source in now.sources if source.id != source_id)
        await self.change_search(_with(now, left))

    def take(self, find_id: str) -> str:
        """Put an offer on the board, with what was read in it. Its desk's id."""
        find = self.shelf.find(find_id)
        if find.desk:
            return find.desk
        posting, reading = find.posting, find.requirements
        # What is being read anew, or cites words the CV data lost, is no use.
        stale = any(misreadings(posting.text, reading, self.shelf.catalogue))
        if stale or self.reader.is_reading(find_id):
            reading = ()
        desk = self.board.add_offer(
            posting.text,
            posting.url,
            company=posting.company,
            title=posting.title,
            place=posting.places[0] if posting.places else "",
            requirements=reading,
        )
        self.shelf.take(find_id, desk.offer.id)
        self.reader.forget(find_id)
        if not reading:
            self.turns.read_offer(desk.offer.id)
        return desk.offer.id

    async def close(self) -> None:
        await self.lookout.close()
        await self.reader.close()


def _with(search: Search, sources: tuple[Source, ...]) -> Search:
    return Search(criteria=search.criteria, focus=search.focus, sources=sources)
