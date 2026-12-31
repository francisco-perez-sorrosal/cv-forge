"""What the control center asks of any agent, whichever program runs it."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel

from cv_forge.control.conversation import Halt


@dataclass(frozen=True, slots=True)
class Reply:
    """What a tool tells the agent. A refusal says what to correct."""

    text: str
    is_refusal: bool = False


@dataclass(frozen=True, slots=True)
class Tool[Arguments: BaseModel]:
    name: str
    description: str
    arguments: type[Arguments]
    run: Callable[[Arguments], Awaitable[Reply]]
    # What the person reads while it is being used: "Writing your CV".
    doing: str


@dataclass(frozen=True, slots=True)
class Order:
    """One turn: what the person said, and what the agent has at hand."""

    instructions: str
    message: str
    tools: Sequence[Tool[Any]]
    # The conversation to take up, or None to begin one.
    session: str | None
    stop: asyncio.Event = field(default_factory=asyncio.Event)


@dataclass(frozen=True, slots=True)
class Writing:
    """A few more letters of what the agent is saying."""

    text: str


@dataclass(frozen=True, slots=True)
class Wrote:
    """A whole message of the agent."""

    text: str


@dataclass(frozen=True, slots=True)
class Using:
    """The agent has begun to use a tool."""

    tool: str


type Event = Writing | Wrote | Using


@dataclass(frozen=True, slots=True)
class Ending:
    """How a turn ended. `halt` is None when the agent was done."""

    session: str | None
    halt: Halt | None = None
    detail: str = ""


class SessionLostError(RuntimeError):
    """The conversation to take up is gone: the turn has to begin a new one."""


class Agent(Protocol):
    async def turn(self, order: Order, hear: Callable[[Event], None]) -> Ending:
        """Run one turn to its end, reporting what happens as it happens."""
        ...
