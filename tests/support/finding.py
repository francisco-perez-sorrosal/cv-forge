"""A finder in a test: whose boards it looks at, and how it looks and reads."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from itertools import count

from cv_forge.control.agent.port import Ending
from cv_forge.control.finder.finder import Finder
from cv_forge.control.finder.sources import Source
from tests.support.control_center import COBOL, PYTHON

ACME = Source(vendor="ashby", token="acme", company="Acme")
BOLT = Source(vendor="lever", token="bolt", company="Bolt")
ONE, TWO = "ashby:acme:one", "ashby:acme:two"
READING = [r.model_dump(mode="json") for r in (PYTHON, COBOL)]
# Nine days after the jobs of the stand-in boards were posted.
TODAY = datetime(2026, 12, 10, 12, tzinfo=UTC)


def ticking(start: datetime) -> Callable[[], datetime]:
    """A clock that moves on by a second each time somebody looks at it."""
    seconds = count()
    return lambda: start + timedelta(seconds=next(seconds))


def reads(**more):
    """An agent that reads the offer as the tests have it read."""

    async def script(order, hear):
        (tool,) = order.tools
        read = tool.arguments.model_validate({"requirements": READING, **more})
        reply = await tool.run(read)
        assert not reply.is_refusal, reply.text
        return Ending("s")

    return script


async def look(finder: Finder, **kwargs) -> None:
    finder.lookout.look(**kwargs or {"no_older_than": timedelta(0)})
    await finder.lookout._looking


async def reading_ends(finder: Finder) -> None:
    await asyncio.gather(*finder.reader._tasks.values(), return_exceptions=True)


async def read(finder: Finder, *ids: str) -> None:
    finder.reader.read(ids)
    await reading_ends(finder)
