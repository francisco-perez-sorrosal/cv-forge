"""Have the agent read postings, each in one go and without a conversation."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from dataclasses import dataclass

from cv_forge.control.agent.port import Agent, Order, Reply, Tool
from cv_forge.control.agent.prompt import posting_message, reading_instructions
from cv_forge.control.agent.tools import ReadOffer, ReadPosting
from cv_forge.control.bell import Bell
from cv_forge.control.board import Refused
from cv_forge.control.conversation import Halt, Halted
from cv_forge.control.finder.shelf import Shelf

AT_ONCE = 2
MOST_AT_A_TIME = 10
# These stop every reading, not only the one that met them.
_FOR_ALL = (Halt.LIMIT, Halt.SIGNED_OUT)
_log = logging.getLogger(__name__)


@dataclass(slots=True)
class Reading:
    """A reading that is waiting, under way, or that came to nothing."""

    has_begun: bool = False
    trouble: Halted | None = None


class Reader:
    def __init__(self, shelf: Shelf, agent: Agent, bell: Bell) -> None:
        self._shelf = shelf
        self._agent = agent
        self._bell = bell
        self._instructions = reading_instructions(shelf.catalogue)
        self._places = asyncio.Semaphore(AT_ONCE)
        self._readings: dict[str, Reading] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self.version = 0

    def reading(self, find_id: str) -> Reading | None:
        return self._readings.get(find_id)

    def is_reading(self, find_id: str) -> bool:
        return find_id in self._tasks

    @property
    def under_way(self) -> int:
        return len(self._tasks)

    def read(self, find_ids: Iterable[str]) -> None:
        wanted = [i for i in dict.fromkeys(find_ids) if i not in self._tasks]
        if len(wanted) + self.under_way > MOST_AT_A_TIME:
            raise Refused(f"Claude reads {MOST_AT_A_TIME} at a time at most.")
        self._shelf.keep(wanted)
        for find_id in wanted:
            self._readings[find_id] = Reading()
            self._tasks[find_id] = asyncio.create_task(self._run(find_id))
        self._changed()

    def stop(self) -> None:
        """Drop every reading that has not ended. Nothing of it was kept."""
        for find_id, task in list(self._tasks.items()):
            self._drop(find_id, task)
        self._changed()

    def forget(self, find_id: str) -> None:
        """Drop the reading of one offer, if there is any."""
        if task := self._tasks.get(find_id):
            self._drop(find_id, task)
            self._changed()

    async def close(self) -> None:
        tasks = list(self._tasks.values())
        self.stop()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _run(self, find_id: str) -> None:
        reading = self._readings[find_id]
        async with self._places:
            reading.has_begun = True
            self._changed()
            try:
                trouble = await self._take(find_id)
            except Refused as gone:
                trouble = Halted(why=Halt.FAILED, detail=str(gone))
            except Exception as error:
                _log.exception("reading %s failed", find_id)
                trouble = Halted(why=Halt.FAILED, detail=str(error))
        del self._tasks[find_id]
        if trouble is None:
            del self._readings[find_id]
        else:
            reading.trouble = trouble
            if trouble.why in _FOR_ALL:
                self.stop()
        self._changed()

    async def _take(self, find_id: str) -> Halted | None:
        """One reading. None when what the offer asks for was recorded."""
        posting = self._shelf.find(find_id).posting
        recorded = False

        async def record(read: ReadPosting) -> Reply:
            nonlocal recorded
            try:
                asked = tuple(r.kept() for r in read.requirements)
                self._shelf.record(find_id, asked, _naming(read))
            except (Refused, ValueError) as error:
                return Reply(f"Not recorded: {error}", is_refusal=True)
            recorded = True
            return Reply("Recorded. You are done: end here, without a word.")

        tool = Tool(
            name="read_offer",
            description="Record what the offer asks for and what answers it.",
            # Its board says who offers a job; of one brought only the text does.
            arguments=ReadOffer if posting.is_brought else ReadPosting,
            run=record,
            doing="Reading the offer",
        )
        message = posting_message(posting)
        order = Order(self._instructions, message, (tool,), session=None)
        ending = await self._agent.turn(order, lambda _: None)
        if recorded:
            return None
        if ending.halt:
            return Halted(why=ending.halt, detail=ending.detail)
        return Halted(why=Halt.FAILED, detail="Claude found nothing to record.")

    def _drop(self, find_id: str, task: asyncio.Task[None]) -> None:
        task.cancel()
        del self._tasks[find_id]
        del self._readings[find_id]

    def _changed(self) -> None:
        self.version += 1
        self._bell.ring()


def _naming(read: ReadPosting) -> dict[str, object]:
    if not isinstance(read, ReadOffer):
        return {}
    places = (read.place,) if read.place else ()
    return {"company": read.company, "title": read.title, "places": places}
