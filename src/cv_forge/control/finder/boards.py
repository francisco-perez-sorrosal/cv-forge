"""Ask companies' job boards for their lists, seldom and openly.

An answer is kept for a while, because it is large and changes slowly: looking
again with other words should not cost a company the same answer twice.
"""

from __future__ import annotations

import asyncio
import gzip
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from typing import Protocol

import httpx2

from cv_forge.control.finder.sources import Source, UnreadableError, Vendor
from cv_forge.data.release import ca_context

TIMEOUT_SECONDS = 60.0
# What Lever's robots file asks for. The others ask for nothing.
_SECONDS_BETWEEN = {Vendor.LEVER: 1.0}
_REFUSALS: dict[int, str] = {
    HTTPStatus.NOT_FOUND: "it has no board under this name",
    HTTPStatus.FORBIDDEN: "it does not answer programs",
    HTTPStatus.TOO_MANY_REQUESTS: "it was asked too often; try later",
}


class Boards(Protocol):
    async def fetch(self, source: Source) -> bytes:
        """The board's whole answer. Raises `UnreadableError` with the reason."""
        ...


class HttpBoards:
    def __init__(self) -> None:
        self._turns: defaultdict[Vendor, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def fetch(self, source: Source) -> bytes:
        pause = _SECONDS_BETWEEN.get(source.vendor)
        if pause is None:
            return await self._ask(source)
        async with self._turns[source.vendor]:
            try:
                return await self._ask(source)
            finally:
                await asyncio.sleep(pause)

    async def _ask(self, source: Source) -> bytes:
        try:
            async with httpx2.AsyncClient(
                timeout=TIMEOUT_SECONDS, verify=ca_context()
            ) as client:
                answer = await client.get(source.address)
        except httpx2.TimeoutException as error:
            raise UnreadableError("it did not answer in time") from error
        except httpx2.HTTPError as error:
            raise UnreadableError("it could not be reached") from error
        if answer.status_code != HTTPStatus.OK:
            code = answer.status_code
            raise UnreadableError(_REFUSALS.get(code, f"it answered with error {code}"))
        return answer.content


class KeptBoards:
    """Boards whose last answers are kept in a folder."""

    def __init__(self, boards: Boards, folder: Path) -> None:
        self._boards = boards
        self._folder = folder

    async def fetch(self, source: Source, *, no_older_than: timedelta) -> bytes:
        path = self._path(source)
        kept = await asyncio.to_thread(_kept, path, no_older_than)
        if kept is not None:
            return kept
        answer = await self._boards.fetch(source)
        await asyncio.to_thread(_keep, path, answer)
        return answer

    def asked_at(self, source: Source) -> datetime | None:
        """When the answer that is kept was given."""
        try:
            return _made(self._path(source))
        except OSError:
            return None

    def _path(self, source: Source) -> Path:
        return self._folder / f"{source.vendor}-{source.token}.json.gz"


def _made(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, UTC)


def _kept(path: Path, no_older_than: timedelta) -> bytes | None:
    try:
        if datetime.now(UTC) - _made(path) > no_older_than:
            return None
        return gzip.decompress(path.read_bytes())
    except (OSError, EOFError):
        return None


def _keep(path: Path, answer: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Renamed when whole, so that a half-written answer is never read.
    unfinished = path.with_suffix(".part")
    unfinished.write_bytes(gzip.compress(answer, compresslevel=1))
    unfinished.replace(path)
