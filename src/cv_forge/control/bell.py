"""Wake whoever is watching when something on the board has changed."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager


class Bell:
    def __init__(self) -> None:
        self._watchers: set[asyncio.Event] = set()
        self.is_closed = False

    def close(self) -> None:
        """Wake everybody a last time: nothing more is going to change."""
        self.is_closed = True
        self.ring()

    def ring(self) -> None:
        for watcher in self._watchers:
            watcher.set()

    @contextmanager
    def watching(self) -> Iterator[asyncio.Event]:
        """An event set at every ring; the watcher clears it before it looks."""
        rung = asyncio.Event()
        self._watchers.add(rung)
        try:
            yield rung
        finally:
            self._watchers.discard(rung)
