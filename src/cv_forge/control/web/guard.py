"""Let in only the person's own browser.

A page of any other site can reach a server on this machine. Three things keep
it out: the server answers only to its own local names, so a foreign name that
points here gets nothing; a key in a cookie no other site can send; and, for
anything that changes something, the page the request comes from.
"""

from __future__ import annotations

import secrets
from http import HTTPStatus
from pathlib import Path

from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

COOKIE = "cv_control"
KEY_PARAMETER = "key"
_READS = frozenset({"GET", "HEAD"})
_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; "
        "img-src 'self'; font-src 'self'; connect-src 'self'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
}
_SIGNED_OUT = (
    "This page needs the address that `cv-forge control` prints when it starts. "
    "Open that one."
)


def key_in(path: Path) -> str:
    """The key kept at *path*, made the first time.

    It outlives a restart, so that an open tab goes on working. A browser does
    not tell ports apart: any other server on this machine that the person opens
    in it is sent the key too.
    """
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.touch(mode=0o600, exist_ok=True)
    key = path.read_text(encoding="utf-8").strip()
    if not key:
        key = secrets.token_urlsafe(32)
        path.write_text(key, encoding="utf-8")
    return key


class Guard:
    """Plain ASGI: the page holds a stream open, which a wrapper that runs the
    app in a task of its own would keep alive after the server is told to stop.
    """

    def __init__(self, app: ASGIApp, *, key: str, hosts: frozenset[str]) -> None:
        self._app = app
        self._key = key
        self._hosts = hosts
        self._origins = frozenset(f"http://{host}" for host in hosts)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self._app(scope, receive, send)
            return
        if scope["type"] != "http":
            raise RuntimeError(f"nothing here speaks {scope['type']}")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(_HEADERS)
            await send(message)

        answer = self._refusal(Request(scope)) or self._app
        await answer(scope, receive, send_with_headers)

    def _refusal(self, request: Request) -> Response | None:
        """The answer for a request that goes no further, or None."""
        if request.headers.get("host") not in self._hosts:
            return _refuse("Unknown host.")
        if self._is_key(request.query_params.get(KEY_PARAMETER)):
            return self._signed_in()
        if not self._is_key(request.cookies.get(COOKIE)):
            return _refuse(_SIGNED_OUT)
        if request.method in _READS:
            return None
        if request.headers.get("origin") not in self._origins:
            return _refuse("This request comes from another page.")
        return None

    def _is_key(self, given: str | None) -> bool:
        return given is not None and secrets.compare_digest(
            given.encode(), self._key.encode()
        )

    def _signed_in(self) -> Response:
        """Move the key from the address, where it would be seen, to a cookie."""
        response = RedirectResponse("/", HTTPStatus.SEE_OTHER)
        response.set_cookie(
            COOKIE, self._key, httponly=True, samesite="strict", max_age=31_536_000
        )
        return response


def _refuse(why: str) -> Response:
    return PlainTextResponse(why, HTTPStatus.FORBIDDEN)
