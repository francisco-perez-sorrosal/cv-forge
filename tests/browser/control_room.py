"""The control center as a person gets it: served, with an agent that plays along."""

from __future__ import annotations

import asyncio
import re
import socket
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import uvicorn

from cv_forge.control.agent.port import Ending, Event, Order, Using, Writing, Wrote
from cv_forge.control.agent.prompt import READ_IT_AGAIN, READ_THE_OFFER
from cv_forge.control.conversation import Halt
from cv_forge.control.finder.find import Search
from cv_forge.control.finder.sources import Source
from cv_forge.control.launch import ControlServer, assemble
from cv_forge.control.offer import Coverage
from cv_forge.control.web.app import create_app
from tests.support.control_center import (
    COBOL,
    PYTHON,
    RecordingPublisher,
    StandInBoards,
    catalogue,
)
from tests.support.job_boards import TEXT, ashby, ashby_job

KEY = "browser-key"
NEW_WORDS = "Builds rankers and tools."
QUESTION = "Which of these decide the job?"
NAMES = {"company": "Acme", "title": "Engineer", "place": "Madrid"}
# One long word, with what means something in an address.
AND_MORE = "/Terraform/CloudFormation/Kubernetes"
DRAFTED = "It now leads with **rankers**.\n\n- Cobol stays open."


ACME = Source(vendor="ashby", token="acme", company="Acme")
# How many days ago each was posted. The last one is older than people look for.
POSTED = {
    "Agent Engineer": 2,
    "Ranking Engineer": 10,
    "Search Engineer": 20,
    "Archive Engineer": 200,
}


def posting(title: str) -> dict:
    # Markup in an offer is text like any other.
    text = f"{TEXT}\n<img src=x onerror=document.title='run'>"
    day = datetime.now(UTC) - timedelta(days=POSTED[title])
    return ashby_job(
        title.split()[0].lower(),
        title=title,
        descriptionPlain=text,
        publishedAt=day.isoformat(),
    )


@dataclass(frozen=True)
class Room:
    origin: str

    @property
    def door(self) -> str:
        """The address the program prints when it starts."""
        return f"{self.origin}/?key={KEY}"


class ObligingAgent:
    """Answers by what it is asked, with no more sense than the tests need."""

    async def turn(self, order: Order, hear: Callable[[Event], None]) -> Ending:
        tools = {tool.name: tool for tool in order.tools}

        async def use(name: str, **arguments) -> None:
            hear(Using(name))
            tool = tools[name]
            reply = await tool.run(tool.arguments.model_validate(arguments))
            assert not reply.is_refusal, reply.text

        asks = [r.model_dump(mode="json") for r in (PYTHON, COBOL)]
        if "sort_gaps" in tools:
            await use("sort_gaps", topics=grouped(order.message))
        elif list(tools) == ["read_offer"]:
            # Its board names an offer. One the person brought has to be named.
            is_named = "title" not in tools["read_offer"].arguments.model_fields
            await use("read_offer", requirements=asks, **{} if is_named else NAMES)
        elif READ_IT_AGAIN in order.message:
            shown = COBOL.model_copy(
                update={"coverage": Coverage.YES, "evidence": ("work-b",)}
            )
            now = [PYTHON.model_dump(mode="json"), shown.model_dump(mode="json")]
            await use("read_offer", requirements=now, **NAMES)
            hear(Wrote("It answers Cobol now."))
        elif READ_THE_OFFER in order.message:
            await use("read_offer", requirements=asks, **NAMES)
            hear(Wrote(QUESTION))
        elif "Draft my CV" in order.message:
            summary = [{"text": NEW_WORDS, "cites": ["work-b"]}]
            await use(
                "write_cv",
                because="Leads with rankers",
                summary=summary,
                publications=[],
            )
            hear(Wrote(DRAFTED))
        elif "Talk for ever" in order.message:
            hear(Writing("Once upon a time"))
            await order.stop.wait()
            hear(Wrote("Once upon a time"))
            return Ending("s", Halt.STOPPED)
        else:
            await use("propose_hand_over", way="files")
            hear(Wrote("It is ready."))
        return Ending("s")


def grouped(message: str) -> list[dict]:
    """The numbered gaps of *message*, under a name that no offer uses."""
    numbers: dict[str, list[int]] = {}
    for number, area in re.findall(r"^(\d+)\. (.+?): ", message, re.MULTILINE):
        numbers.setdefault(area + AND_MORE, []).append(int(number))
    return [{"name": name, "gaps": own} for name, own in numbers.items()]


@contextmanager
def control_room(home: Path) -> Iterator[Room]:
    """Serve it from a thread, on a port of its own, until the block ends."""
    listener = socket.create_server(("127.0.0.1", 0))
    host = f"127.0.0.1:{listener.getsockname()[1]}"
    server: list[ControlServer] = []
    ready = threading.Event()

    async def serve() -> None:
        center = assemble(
            home,
            catalogue(),
            ObligingAgent(),
            RecordingPublisher(),
            StandInBoards(
                acme=ashby(*map(posting, POSTED)),
                # Not on the list until a test adds it.
                cog=ashby(posting("Agent Engineer")),
            ),
        )
        center.finder.shelf.change_search(Search(sources=(ACME,)))
        app = create_app(center, key=KEY, hosts=frozenset({host}))
        config = uvicorn.Config(app, log_level="error", timeout_graceful_shutdown=1)
        server.append(ControlServer(config, center.bell))
        ready.set()
        await server[0].serve(sockets=[listener])

    thread = threading.Thread(target=lambda: asyncio.run(serve()), daemon=True)
    thread.start()
    ready.wait(timeout=10)
    try:
        yield Room(f"http://{host}")
    finally:
        server[0].should_exit = True
        thread.join(timeout=10)
