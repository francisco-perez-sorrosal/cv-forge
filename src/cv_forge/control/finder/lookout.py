"""Look at the boards: when the person asks, and once a day after that."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from cv_forge.control.bell import Bell
from cv_forge.control.finder.boards import KeptBoards
from cv_forge.control.finder.criteria import Criteria
from cv_forge.control.finder.posting import Posting
from cv_forge.control.finder.shelf import Shelf
from cv_forge.control.finder.sources import (
    Listing,
    Source,
    UnreadableError,
    listing_in,
)
from cv_forge.control.finder.vocabulary import Found, Vocabulary

AT_ONCE = 5
EVERY = timedelta(hours=20)
# Asked for by hand, an answer of this morning is not good enough.
FRESH = timedelta(minutes=30)
SECONDS_BETWEEN_GLANCES = 600
_log = logging.getLogger(__name__)


@dataclass(slots=True)
class Progress:
    done: int
    of: int


class Lookout:
    def __init__(
        self,
        shelf: Shelf,
        boards: KeptBoards,
        bell: Bell,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._shelf = shelf
        self._boards = boards
        self._bell = bell
        self._now = now
        self._looking: asyncio.Task[None] | None = None
        self._watching: asyncio.Task[None] | None = None
        self._no_older_than = EVERY
        self.version = 0
        self.progress: Progress | None = None

    @property
    def is_due(self) -> bool:
        """Whether a day has gone by since the last look. The first is asked for."""
        looked = self._shelf.looked
        if looked is None or self.progress:
            return False
        return self._now() - looked.at > EVERY

    def look(self, *, no_older_than: timedelta = FRESH) -> None:
        """Begin a look, in the place of one that is under way.

        It takes no older answers than the one it replaces would have.
        """
        if self._looking and not self._looking.done():
            self._looking.cancel()
            no_older_than = min(no_older_than, self._no_older_than)
        self._no_older_than = no_older_than
        self._looking = asyncio.create_task(self._look(no_older_than))

    async def check(self, source: Source) -> None:
        """See that there is a board to look at. Raises `UnreadableError`."""
        answer = await self._boards.fetch(source, no_older_than=EVERY)
        await asyncio.to_thread(listing_in, source, answer, lambda _: False)

    def start(self) -> None:
        self._watching = asyncio.create_task(self._watch())

    async def close(self) -> None:
        tasks = [task for task in (self._watching, self._looking) if task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _watch(self) -> None:
        """Order what is there, then look again whenever a day has gone by.

        The clock is asked every few minutes: a computer that slept through the
        hour would otherwise wait for another day.
        """
        await self.put_in_order()
        while True:
            if self.is_due:
                self.look()
            await asyncio.sleep(SECONDS_BETWEEN_GLANCES)

    async def put_in_order(self) -> None:
        postings = [find.posting for find in self._shelf.finds()]
        words = self._shelf.vocabulary()
        self._shelf.learn(await asyncio.to_thread(_shared, words, postings))

    async def _look(self, no_older_than: timedelta) -> None:
        search, words = self._shelf.search, self._shelf.vocabulary()
        places = asyncio.Semaphore(AT_ONCE)
        troubles: dict[str, str] = {}
        self._report(Progress(0, len(search.sources)))

        async def ask(source: Source) -> None:
            async with places:
                try:
                    answer = await self._boards.fetch(
                        source, no_older_than=no_older_than
                    )
                    listing, found = await asyncio.to_thread(
                        _read, source, answer, search.criteria, words
                    )
                    self._shelf.receive(source, listing, found)
                except UnreadableError as error:
                    troubles[source.id] = str(error)
                except Exception:
                    # One board must not keep the others from being read.
                    _log.exception("reading the board %s failed", source.id)
                    troubles[source.id] = "it could not be read"
            if self.progress:
                self._report(Progress(self.progress.done + 1, self.progress.of))

        try:
            await asyncio.gather(*map(ask, search.sources))
            answered = (s for s in search.sources if s.id not in troubles)
            given = filter(None, map(self._boards.asked_at, answered))
            self._shelf.end_look(min(given, default=None), troubles)
        finally:
            if self._looking is asyncio.current_task():
                self._report(None)

    def _report(self, progress: Progress | None) -> None:
        self.progress = progress
        self.version += 1
        self._bell.ring()


def _read(
    source: Source, answer: bytes, criteria: Criteria, words: Vocabulary
) -> tuple[Listing, dict[str, Found]]:
    listing = listing_in(source, answer, criteria.wants)
    return listing, _shared(words, listing.postings)


def _shared(
    words: Vocabulary, postings: list[Posting] | tuple[Posting, ...]
) -> dict[str, Found]:
    return {p.id: words.found_in(p.title, p.text, but=p.company) for p in postings}
