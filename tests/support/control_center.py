"""A control center on fixture data, with a scripted agent and publisher."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path

from cv_forge.control.agent.port import Ending, Event, Order
from cv_forge.control.catalogue import Catalogue
from cv_forge.control.finder.sources import Source, UnreadableError
from cv_forge.control.launch import assemble
from cv_forge.control.links import Link, NotSeenYetError, PublishingError, Site
from cv_forge.control.offer import Coverage, Need, Requirement
from cv_forge.control.web.app import ControlCenter
from cv_forge.models.resume import Resume
from cv_forge.typeset.two_page import (
    Content,
    DoesNotFitError,
    Layout,
    Typeset,
    TypesettingError,
)
from tests.support.two_page_data import RESUME, spec_with

OFFER = (
    "Acme seeks an engineer.\nYou know Python and\nhave built rankers. Cobol a plus."
)
PYTHON = Requirement(
    quote="know Python",
    area="Python",
    coverage=Coverage.PARTLY,
    evidence=("work-b",),
    missing="No year is given",
)
COBOL = Requirement(
    quote="Cobol a plus", area="Cobol", need=Need.PLUS, coverage=Coverage.NO
)
# Words that make the stand-in press fail the way the real one can.
TOO_LONG = "far too long"
NO_PROGRAM = "no program"

type Script = Callable[[Order, Callable[[Event], None]], Awaitable[Ending]]


def catalogue(**changes) -> Catalogue:
    public = spec_with(
        experience=[
            {"role": "work-own", "projects": ["proj-own"]},
            {
                "role": "work-b",
                "statements": [
                    {"from": "proj-b", "begins": "Improved recall", "named": True}
                ],
            },
        ],
        earlier=[
            {"role": "work-a", "statement": {"from": "proj-a", "begins": "Served"}}
        ],
        skills=[{"label": "Languages", "keywords": ["Python"]}],
        publications=["pub-a"],
        emphasis={"bold": ["ranker", "tool"]} if changes.get("bold") else {},
    )
    return Catalogue(Resume.model_validate(RESUME), public)


def statement(beginning: str, of: Catalogue) -> str:
    """The id of the statement that begins so."""
    (found,) = (s.id for s in of.statements.values() if s.text.startswith(beginning))
    return found


class ScriptedAgent:
    """Plays one script a turn, in order, and keeps what it was asked."""

    def __init__(self, *scripts: Script) -> None:
        self.scripts = list(scripts)
        self.orders: list[Order] = []

    async def turn(self, order: Order, hear: Callable[[Event], None]) -> Ending:
        self.orders.append(order)
        return await self.scripts.pop(0)(order, hear)


class RecordingPublisher:
    """Publishes nowhere, and fails when told to."""

    def __init__(self) -> None:
        self.taken: set[str] = set()
        self.sites: dict[str, Site] = {}
        self.fails_with: str | None = None
        # Whether a site it took is not to be seen yet.
        self.is_slow = False

    def unavailable(self) -> str | None:
        return None

    async def is_taken(self, app: str) -> bool:
        return app in self.taken

    async def publish(self, link: Link, site: Site) -> None:
        self._fail_if_told()
        self.sites[link.app] = site
        if self.is_slow:
            raise NotSeenYetError("not there yet")

    async def withdraw(self, link: Link) -> None:
        # As a real one does, it lets others act before it is done.
        await asyncio.sleep(0)
        self._fail_if_told()
        self.sites.pop(link.app, None)

    def _fail_if_told(self) -> None:
        if self.fails_with:
            raise PublishingError(self.fails_with)


class StandInBoards:
    """Boards that answer with what a test put there, and count the asking."""

    def __init__(self, **answers: bytes | str) -> None:
        # By the token of the board. Words are the reason why it cannot be read.
        self.answers = answers
        self.asked: list[str] = []

    async def fetch(self, source: Source) -> bytes:
        self.asked.append(source.token)
        answer = self.answers.get(source.token, "it has no board under this name")
        if isinstance(answer, str):
            raise UnreadableError(answer)
        return answer


def typeset_without_a_program(content: Content, layout: Layout) -> Typeset:
    """What the press would make, told apart by its content."""
    said = str(content)
    if TOO_LONG in said:
        raise DoesNotFitError
    if NO_PROGRAM in said:
        raise TypesettingError("typst is not installed")
    pages = (b"page one", b"page two")
    return Typeset(f"{layout}: {said}".encode(), pages, b"source", scale=1.0)


def control_center(
    home: Path,
    *scripts: Script,
    publisher: RecordingPublisher | None = None,
    boards: StandInBoards | None = None,
) -> ControlCenter:
    return assemble(
        home,
        catalogue(),
        ScriptedAgent(*scripts),
        publisher or RecordingPublisher(),
        boards or StandInBoards(),
    )


def desk_for(center: ControlCenter, text: str = OFFER, whence: str = "") -> str:
    """A CV for an offer the person brought, which nobody has read."""
    find = center.finder.shelf.bring(text, whence)
    desk = center.board.add_offer(text, find.posting.url).offer.id
    center.finder.shelf.take(find.posting.id, desk)
    return desk
