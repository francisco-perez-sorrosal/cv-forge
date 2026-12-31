"""The ASGI app: the MCP protocol at `POST /mcp`, health at `GET /healthz`.

`create_app(provider)` takes a provider that already holds validated data, so
the app has no "nothing loaded yet" state to answer for. HTTP is stateless,
because Wasmer Edge may send each request to another instance.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import anyio
import uvicorn
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from cv_forge import __version__
from cv_forge.data.provider import CvDataProvider, Fresh, Pinned, RefreshState, Stale
from cv_forge.data.snapshot import BakedSnapshot, DataOrigin, LocalDir, ReleaseAssets

# Importing a module registers the resources and tools it declares.
from cv_forge.mcp import resources  # noqa: F401
from cv_forge.mcp.server import bound_provider, mcp
from cv_forge.mcp.tools import data, query, semantic, summarize  # noqa: F401

DEFAULT_PORT = 10000

# Nothing in front of a local server checks who asks, so it answers only to
# local names ("testserver" is the in-process test client's). A frontend on
# another origin is added with `CV_ALLOWED_ORIGINS`, separated by commas.
_LOCAL_HOSTS = ["127.0.0.1:*", "localhost:*", "[::1]:*", "testserver"]
_LOCAL_ORIGINS = ["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"]


def create_app(provider: CvDataProvider) -> Starlette:
    """The app behind the Edge entrypoint and `cv-forge serve`."""
    mcp_app = mcp.streamable_http_app(
        stateless_http=True, transport_security=_transport_security()
    )
    # Read now: the next `create_app()` in this process replaces it on `mcp`.
    session_manager = mcp.session_manager

    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        # The refresh loop ends before the session manager it runs inside.
        stop = anyio.Event()
        async with session_manager.run(), anyio.create_task_group() as tasks:
            tasks.start_soon(provider.run_refresh_loop, stop)
            try:
                yield
            finally:
                stop.set()

    app = Starlette(
        routes=[Route("/healthz", _healthz(provider)), *mcp_app.routes],
        middleware=[Middleware(_BindProviderMiddleware, provider=provider)],
        lifespan=lifespan,
    )
    app.state.provider = provider
    return app


def serve_http(app: Starlette, *, port: int | None = None) -> None:
    """Serve until stopped, where `HOST` and `PORT` say unless told a port."""
    host = os.environ.get("HOST", "0.0.0.0")
    uvicorn.run(app, host=host, port=port or _port_from_env(), log_level="info")


def _port_from_env() -> int:
    return int(os.environ.get("PORT", os.environ.get("FASTMCP_PORT", DEFAULT_PORT)))


def _transport_security() -> TransportSecuritySettings:
    # Set on Wasmer Edge, which checks the public hostname before this app.
    if os.environ.get("CV_TRUST_HOST") == "1":
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)
    more = os.environ.get("CV_ALLOWED_ORIGINS", "").split(",")
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=_LOCAL_HOSTS,
        allowed_origins=[*_LOCAL_ORIGINS, *filter(None, map(str.strip, more))],
    )


class _BindProviderMiddleware:
    """Gives every HTTP request the data of the app it came in through."""

    def __init__(self, app: ASGIApp, *, provider: CvDataProvider) -> None:
        self._app = app
        self._provider = provider

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        with bound_provider(self._provider):
            await self._app(scope, receive, send)


# --- Health ---


def _healthz(provider: CvDataProvider) -> Callable[[Request], Awaitable[JSONResponse]]:
    async def healthz(request: Request) -> JSONResponse:
        return JSONResponse(_health(provider))

    return healthz


def _health(provider: CvDataProvider) -> dict[str, object]:
    return {
        "status": "ok",
        "origin": _origin(provider.snapshot.origin),
        "release_tag": provider.current_tag,
        "loaded_at": provider.snapshot.loaded_at.isoformat(),
        "cv_forge_version": __version__,
        **_refresh(provider.state),
    }


def _refresh(state: RefreshState) -> dict[str, object]:
    """How fresh the data is. A pinned server never refreshes, so it has no
    failures to count, and only a stale one has an error to tell."""
    match state:
        case Pinned():
            return {"refresh_state": "pinned"}
        case Fresh(last_success_at=at):
            return {
                "refresh_state": "fresh",
                "consecutive_failures": 0,
                "last_success_at": at.isoformat(),
            }
        case Stale(last_success_at=at, last_error=error, consecutive_failures=count):
            return {
                "refresh_state": "stale",
                "consecutive_failures": count,
                **({"last_success_at": at.isoformat()} if at else {}),
                "last_error": error,
            }


def _origin(origin: DataOrigin) -> dict[str, object]:
    match origin:
        case LocalDir(path=path):
            return {"kind": "local_dir", "path": str(path)}
        case ReleaseAssets(tag=tag, published_at=at):
            return {"kind": "release", "tag": tag, "published_at": at.isoformat()}
        case BakedSnapshot(staged_at=at, tag=tag):
            return {"kind": "baked", "staged_at": at.isoformat(), "tag": tag}
