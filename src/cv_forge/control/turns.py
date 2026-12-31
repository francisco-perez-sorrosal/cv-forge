"""Run the agent's turns: one at a time for an offer, a few at once in all."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine, Sequence
from dataclasses import dataclass, field
from typing import Any

from cv_forge.control.agent.port import (
    Agent,
    Ending,
    Event,
    Order,
    SessionLostError,
    Tool,
    Using,
    Writing,
    Wrote,
)
from cv_forge.control.agent.prompt import (
    READ_THE_OFFER,
    changes_since,
    instructions,
    message,
    opening,
)
from cv_forge.control.agent.tools import Workbench
from cv_forge.control.bell import Bell
from cv_forge.control.board import Board, Refused
from cv_forge.control.conversation import Author, Halt, Halted, Said

AT_ONCE = 2
# For an agent to end by itself once it was told to.
SECONDS_TO_STOP = 8
_log = logging.getLogger(__name__)


@dataclass(slots=True)
class Turn:
    """A turn under way, as the person sees it."""

    desk_id: str
    doing: str = ""
    # What the agent is saying, until the message is whole and on the board.
    text: str = ""
    stop: asyncio.Event = field(default_factory=asyncio.Event)
    has_begun: bool = False


class Turns:
    def __init__(self, board: Board, agent: Agent, bell: Bell) -> None:
        self._board = board
        self._agent = agent
        self._bell = bell
        # Moves on when a turn begins or ends.
        self.version = 0
        self._instructions = instructions(board.catalogue)
        self._slots = asyncio.Semaphore(AT_ONCE)
        self._running: dict[str, Turn] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    @property
    def under_way(self) -> int:
        return len(self._running)

    def running(self, desk_id: str) -> Turn | None:
        return self._running.get(desk_id)

    def say(self, desk_id: str, text: str, about: str | None = None) -> None:
        """What the person says to the agent, and the turn that answers it."""
        if not text.strip():
            raise Refused("Write something first.")
        self._refuse_while_running(desk_id)
        said = Said(by=Author.YOU, text=text.strip(), about=about)
        history = changes_since(self._board.messages(desk_id))
        self._board.add_message(desk_id, said)
        self._start(desk_id, history + said.text, about)

    def read_offer(self, desk_id: str) -> None:
        self._refuse_while_running(desk_id)
        self._start(desk_id, READ_THE_OFFER, None)

    def again(self, desk_id: str) -> None:
        """Take up the last thing asked, after a turn that did not end."""
        self._refuse_while_running(desk_id)
        for past in reversed(self._board.messages(desk_id)):
            if isinstance(past, Said) and past.by is Author.YOU:
                return self._start(desk_id, past.text, past.about)
        return self._start(desk_id, READ_THE_OFFER, None)

    def stop(self, desk_id: str) -> None:
        if turn := self._running.get(desk_id):
            turn.stop.set()
            turn.doing = "Stopping"
            self._bell.ring()

    async def close(self) -> None:
        """End every turn. What was written stays; the talk can be taken up."""
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    def _refuse_while_running(self, desk_id: str) -> None:
        self._board.desk(desk_id)
        if desk_id in self._running:
            raise Refused("Claude is still answering. Wait, or stop it first.")

    def _start(self, desk_id: str, words: str, about: str | None) -> None:
        turn = Turn(desk_id, doing="Waiting for another offer")
        self._running[desk_id] = turn
        self.version += 1
        task = asyncio.create_task(self._run(turn, words, about))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        self._bell.ring()

    async def _run(self, turn: Turn, words: str, about: str | None) -> None:
        try:
            ending = await self._or_stopped(turn, self._converse(turn, words, about))
            self._board.remember_session(turn.desk_id, ending.session)
            halted = ending.halt and Halted(why=ending.halt, detail=ending.detail)
        except Exception as error:
            # Whatever went wrong, the person must not be left waiting.
            _log.exception("a turn of %s failed", turn.desk_id)
            halted = Halted(why=Halt.FAILED, detail=str(error))
        finally:
            del self._running[turn.desk_id]
            self.version += 1
            self._bell.ring()
        if halted:
            self._board.add_message(turn.desk_id, halted)

    async def _or_stopped(
        self, turn: Turn, converse: Coroutine[Any, Any, Ending]
    ) -> Ending:
        """How the conversation ends, by itself or by the person's *Stop*.

        One that waits for its place is dropped at once. An agent at work gets a
        moment to end well; one that does not answer is left behind.
        """
        talk = asyncio.create_task(converse)
        stopped = asyncio.create_task(turn.stop.wait())
        try:
            await asyncio.wait({talk, stopped}, return_when=asyncio.FIRST_COMPLETED)
            if turn.has_begun and not talk.done():
                await asyncio.wait({talk}, timeout=SECONDS_TO_STOP)
            if talk.done():
                return talk.result()
            return Ending(self._board.desk(turn.desk_id).session, Halt.STOPPED)
        finally:
            stopped.cancel()
            if talk.cancel():
                await asyncio.wait({talk}, timeout=SECONDS_TO_STOP)

    async def _converse(self, turn: Turn, words: str, about: str | None) -> Ending:
        async with self._slots:
            turn.has_begun = True
            turn.doing = "Thinking"
            self._bell.ring()
            try:
                return await self._take(turn, words, about)
            except SessionLostError:
                self._board.remember_session(turn.desk_id, None)
                return await self._take(turn, words, about)

    async def _take(self, turn: Turn, words: str, about: str | None) -> Ending:
        desk = self._board.desk(turn.desk_id)
        cv = self._board.cv(turn.desk_id)
        tools = Workbench(self._board, turn.desk_id).tools()
        text = message(desk, cv, self._board.catalogue, words, about)
        if desk.session is None:
            history = self._board.messages(turn.desk_id)
            text = f"{opening(desk, history)}\n\n{text}"
        order = Order(self._instructions, text, tools, desk.session, turn.stop)
        return await self._agent.turn(order, lambda e: self._hear(turn, tools, e))

    def _hear(self, turn: Turn, tools: Sequence[Tool[Any]], event: Event) -> None:
        if self._running.get(turn.desk_id) is not turn:
            return  # Left behind: the person was told that it stopped.
        match event:
            case Writing(text):
                turn.doing = "Writing"
                turn.text += text
            case Wrote(text):
                turn.text = ""
                turn.doing = "Thinking"
                said = Said(by=Author.CLAUDE, text=text)
                self._board.add_message(turn.desk_id, said)
            case Using(name):
                known = (tool.doing for tool in tools if tool.name == name)
                turn.doing = next(known, "Working")
        self._bell.ring()
