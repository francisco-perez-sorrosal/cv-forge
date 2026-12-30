"""The control center's web server: one page, its data and its commands.

The page never polls. It holds one stream open, on which the server puts the
overview, the desk in view and the turn under way, each whole and only when it
differs from the last one sent. A browser that reconnects is up to date.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

from pydantic import ValidationError
from sse_starlette.sse import EventSourceResponse
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from cv_forge.control.bell import Bell
from cv_forge.control.board import Board, Refused
from cv_forge.control.publishing import Publishing
from cv_forge.control.turns import Turns
from cv_forge.control.view import (
    Json,
    catalogue_view,
    desk_view,
    overview_view,
    turn_view,
)
from cv_forge.control.web.commands import COMMAND, AddOffer, carry_out
from cv_forge.control.web.guard import Guard

STATIC = Path(__file__).parent / "static"
# Letters arrive faster than anybody reads: gather them for this long.
SECONDS_TO_GATHER = 0.05
SECONDS_BETWEEN_PINGS = 15
_FOREVER = {"Cache-Control": "private, max-age=31536000, immutable"}
_FRESH = {"Cache-Control": "no-store"}


@dataclass(frozen=True, slots=True)
class ControlCenter:
    board: Board
    turns: Turns
    publishing: Publishing
    bell: Bell


def create_app(center: ControlCenter, *, key: str, hosts: frozenset[str]) -> Starlette:
    web = _Web(center)

    @asynccontextmanager
    async def lifespan(_: Starlette) -> AsyncIterator[None]:
        yield
        await center.turns.close()
        await center.publishing.close()

    return Starlette(
        routes=[
            Route("/", web.page),
            Route("/api/catalogue", web.catalogue),
            Route("/api/events", web.events),
            Route("/api/offers", web.add_offer, methods=["POST"]),
            Route("/api/offers/{desk}", web.command, methods=["POST"]),
            Route("/api/offers/{desk}/files/{folder}/{kind}", web.file),
            Route("/api/proofs/{digest}/{number:int}", web.proof_page),
            Mount("/static", StaticFiles(directory=STATIC)),
        ],
        middleware=[Middleware(Guard, key=key, hosts=hosts)],
        exception_handlers={Refused: _refused, ValidationError: _not_understood},
        lifespan=lifespan,
    )


class _Web:
    def __init__(self, center: ControlCenter) -> None:
        self._center = center
        self._board = center.board

    async def page(self, _: Request) -> Response:
        return FileResponse(STATIC / "index.html", headers=_FRESH)

    async def catalogue(self, _: Request) -> Response:
        return JSONResponse(catalogue_view(self._board), headers=_FRESH)

    async def add_offer(self, request: Request) -> Response:
        wanted = AddOffer.model_validate_json(await request.body())
        desk = self._board.add_offer(wanted.text, wanted.url)
        self._center.turns.read_offer(desk.offer.id)
        return JSONResponse({"id": desk.offer.id}, HTTPStatus.CREATED)

    async def command(self, request: Request) -> Response:
        command = COMMAND.validate_json(await request.body())
        center = self._center
        await carry_out(
            command,
            request.path_params["desk"],
            center.board,
            center.turns,
            center.publishing,
        )
        return JSONResponse({"done": True})

    async def file(self, request: Request) -> Response:
        """A file of an approved version, under a name fit to be sent."""
        asked = request.path_params
        # Only names the board gave: nothing asked for becomes part of a path.
        desk = self._board.desk(asked["desk"])
        named = {approval.folder for approval in (desk.approval, desk.sent) if approval}
        folder = asked["folder"]
        kept = folder in named and self._board.files.find(desk.offer.id, folder)
        if not kept:
            raise Refused("That version was never approved.")
        files = {"pdf": kept.pdf, "source": kept.source}
        path = files.get(asked["kind"])
        if path is None:
            raise Refused("There is no such file.")
        name = f"{kept.stem}{path.suffix}"
        return FileResponse(path, filename=name, headers=_FRESH)

    async def proof_page(self, request: Request) -> Response:
        asked = request.path_params
        picture = self._board.press.page(asked["digest"], asked["number"])
        if picture is None:
            raise Refused("This page is no longer kept. Reload.")
        # Named by its content: the same address is always the same picture.
        return Response(picture, media_type="image/png", headers=_FOREVER)

    async def events(self, request: Request) -> Response:
        desk_id = request.query_params.get("desk")
        if desk_id is not None:
            self._board.desk(desk_id)
        return EventSourceResponse(self._stream(desk_id), ping=SECONDS_BETWEEN_PINGS)

    async def _stream(self, desk_id: str | None) -> AsyncIterator[dict[str, str]]:
        sent: dict[str, str] = {}
        seen: tuple[int, int] | None = None
        with self._center.bell.watching() as rung:
            while not self._center.bell.is_closed:
                rung.clear()
                parts: dict[str, Callable[[], Json | None]] = {}
                version = (self._board.version, self._center.turns.version)
                if seen != version:
                    seen = version
                    parts |= self._views(desk_id)
                if desk_id is not None:
                    running = self._center.turns.running(desk_id)
                    parts["turn"] = lambda running=running: turn_view(running)
                for name, view in parts.items():
                    data = json.dumps(view(), ensure_ascii=False)
                    if sent.get(name) != data:
                        sent[name] = data
                        yield {"event": name, "data": data}
                await rung.wait()
                await asyncio.sleep(SECONDS_TO_GATHER)

    def _views(self, desk_id: str | None) -> dict[str, Callable[[], Json | None]]:
        center = self._center
        views = {"overview": lambda: overview_view(center.board, center.turns)}
        if desk_id is not None:
            views["desk"] = lambda: desk_view(
                center.board, center.turns, center.publishing, desk_id
            )
        return views


async def _refused(_: Request, error: Exception) -> Response:
    return JSONResponse({"error": str(error)}, HTTPStatus.CONFLICT)


async def _not_understood(_: Request, error: Exception) -> Response:
    assert isinstance(error, ValidationError)
    first = error.errors()[0]
    where = ".".join(str(part) for part in first["loc"])
    return JSONResponse(
        {"error": f"{where}: {first['msg']}"}, HTTPStatus.UNPROCESSABLE_ENTITY
    )
