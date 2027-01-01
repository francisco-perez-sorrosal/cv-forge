"""Have the agent say which gaps are the same, whatever each offer calls them."""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from collections.abc import Callable, Mapping
from itertools import islice

from cv_forge.control.agent.errand import do_errand
from cv_forge.control.agent.port import Agent, Reply, Tool
from cv_forge.control.agent.prompt import SORTING_RULES, gaps_message
from cv_forge.control.agent.tools import SortGaps
from cv_forge.control.bell import Bell
from cv_forge.control.board import Refused
from cv_forge.control.conversation import Halt, Halted
from cv_forge.control.gaps.ledger import Ledger
from cv_forge.control.gaps.topic import Point
from cv_forge.control.offer import Requirement

MOST_AT_A_TIME = 120
# With one offer nothing can come back.
FEWEST_OFFERS = 2
_log = logging.getLogger(__name__)


class Sorter:
    """Groups new gaps once a reading brought them, and all when asked to."""

    def __init__(
        self, ledger: Ledger, agent: Agent, bell: Bell, is_busy: Callable[[], bool]
    ) -> None:
        """*is_busy* tells whether an offer may be being read, here or at its desk."""
        self._ledger = ledger
        self._agent = agent
        self._bell = bell
        self._is_busy = is_busy
        self._tried: frozenset[Point] = frozenset()
        self._sorting: asyncio.Task[None] | None = None
        self._watching: asyncio.Task[None] | None = None
        self.trouble: Halted | None = None
        self.version = 0

    @property
    def is_sorting(self) -> bool:
        return self._sorting is not None

    @property
    def can_sort(self) -> bool:
        """Whether there is anything to compare."""
        offers = {point.offer for point in self._ledger.gaps()}
        return len(offers) >= FEWEST_OFFERS and not self.is_sorting

    def start(self) -> None:
        # What is there already waits until the person asks or reads another offer.
        self._tried = frozenset(self._ledger.ungrouped())
        self._watching = asyncio.create_task(self._watch())

    async def close(self) -> None:
        tasks = [task for task in (self._watching, self._sorting) if task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def sort_anew(self) -> None:
        """Group everything again but what the person answered."""
        gaps = self._ledger.ungrouped(anew=True)
        if not gaps or not self.can_sort:
            raise Refused("There is nothing to compare now.")
        # What is too much for one turn is new again, and comes in the next.
        self._tried -= gaps.keys()
        self._begin(gaps, anew=True)

    def stop(self) -> None:
        """Leave the gaps as they are. What was being grouped waits for the person."""
        if self._sorting:
            self._sorting.cancel()
            self._sorting = None
            self._changed()

    async def _watch(self) -> None:
        seen = None
        with self._bell.watching() as rung:
            while True:
                await rung.wait()
                rung.clear()
                # The bell also rings for every few letters that the agent writes.
                now = (self._ledger.state, self._is_busy(), self.is_sorting)
                if now != seen:
                    seen = now
                    self._sort_what_is_new()

    def _sort_what_is_new(self) -> None:
        """Once for what each reading brought: what failed waits for the person."""
        # A gap that was gone for a while is new when it comes back.
        self._tried = self._tried.intersection(self._ledger.gaps())
        if self._is_busy() or not self.can_sort:
            return
        new = self._ledger.ungrouped()
        if not self._tried.issuperset(new):
            self._begin(new, anew=False)

    def _begin(self, gaps: Mapping[Point, Requirement], *, anew: bool) -> None:
        # What was never tried goes first, or too many others would keep it out.
        new_first = sorted(gaps.items(), key=lambda gap: gap[0] in self._tried)
        given = dict(islice(new_first, MOST_AT_A_TIME))
        self._tried |= given.keys()
        self._sorting = asyncio.create_task(self._run(given, anew=anew))
        self._changed()

    async def _run(self, given: Mapping[Point, Requirement], *, anew: bool) -> None:
        try:
            self.trouble = await self._take(given, anew=anew)
        except Exception as error:
            _log.exception("grouping the gaps failed")
            self.trouble = Halted(why=Halt.FAILED, detail=str(error))
        self._sorting = None
        self._changed()

    async def _take(
        self, given: Mapping[Point, Requirement], *, anew: bool
    ) -> Halted | None:
        points = list(given)

        async def record(found: SortGaps) -> Reply:
            if wrong := _mistakes(found, len(points)):
                return Reply(f"Not recorded: {wrong}", is_refusal=True)
            groups: dict[str, list[Point]] = {}
            for topic in found.topics:
                own = [points[number - 1] for number in topic.gaps]
                groups.setdefault(topic.name, []).extend(own)
            self._ledger.group(groups, anew=anew)
            return Reply("Recorded. You are done: end here, without a word.")

        tool = Tool(
            name="sort_gaps",
            description="Record which gaps are the same.",
            arguments=SortGaps,
            run=record,
            doing="Grouping the gaps",
        )
        names = [topic.name for topic in self._ledger.standing(anew=anew)]
        return await do_errand(
            self._agent,
            SORTING_RULES,
            gaps_message(names, given.values()),
            tool,
            undone="Claude did not group them.",
        )

    def _changed(self) -> None:
        self.version += 1
        self._bell.ring()


def _mistakes(found: SortGaps, how_many: int) -> str:
    """What keeps every gap from having one place."""
    placed = Counter(number for topic in found.topics for number in topic.gaps)
    given = range(1, how_many + 1)
    wrong = {
        "there is no gap": [n for n in placed if n not in given],
        "in two topics": [n for n, times in placed.items() if times > 1],
        "in no topic": [n for n in given if n not in placed],
    }
    return "; ".join(f"{why}: {sorted(ns)}" for why, ns in wrong.items() if ns)
