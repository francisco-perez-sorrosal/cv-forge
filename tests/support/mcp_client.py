"""Talks to the MCP server's app in this process, as a client would over HTTP."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio
import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from starlette.types import ASGIApp

HOST = "http://testserver"


@asynccontextmanager
async def http_client(app: ASGIApp) -> AsyncIterator[httpx2.AsyncClient]:
    """A client of *app* while it runs. An app can be run only once."""
    async with (
        _running(app),
        httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url=HOST
        ) as client,
    ):
        yield client


@asynccontextmanager
async def mcp_session(client: httpx2.AsyncClient) -> AsyncIterator[ClientSession]:
    async with (
        streamable_http_client(f"{HOST}/mcp", http_client=client) as (read, write),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        yield session


@asynccontextmanager
async def _running(app: ASGIApp) -> AsyncIterator[None]:
    """What a server does around the requests: the app's startup and shutdown."""
    started = anyio.Event()
    ask, asked = anyio.create_memory_object_stream[dict](1)

    async def send(message: dict) -> None:
        assert message["type"] != "lifespan.startup.failed", message
        if message["type"] == "lifespan.startup.complete":
            started.set()

    async with ask, asked, anyio.create_task_group() as tasks:
        tasks.start_soon(app, {"type": "lifespan"}, asked.receive, send)
        await ask.send({"type": "lifespan.startup"})
        await started.wait()
        try:
            yield
        finally:
            await ask.send({"type": "lifespan.shutdown"})
