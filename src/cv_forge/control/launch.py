"""Put the control center together and serve it on this machine."""

from __future__ import annotations

import fcntl
import os
import socket
import threading
import webbrowser
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

import uvicorn

from cv_forge.control.agent.claude import ClaudeAgent
from cv_forge.control.agent.port import Agent
from cv_forge.control.bell import Bell
from cv_forge.control.board import Board
from cv_forge.control.catalogue import Catalogue
from cv_forge.control.files import ApprovedFiles
from cv_forge.control.finder.boards import Boards, HttpBoards, KeptBoards
from cv_forge.control.finder.finder import Finder
from cv_forge.control.finder.lookout import Lookout
from cv_forge.control.finder.reader import Reader
from cv_forge.control.finder.shelf import Shelf
from cv_forge.control.gaps.ledger import Ledger
from cv_forge.control.gaps.sorter import Sorter
from cv_forge.control.links import Publisher, WasmerPublisher
from cv_forge.control.publishing import Publishing
from cv_forge.control.store import Store
from cv_forge.control.turns import Turns
from cv_forge.control.web.app import ControlCenter, create_app
from cv_forge.control.web.guard import KEY_PARAMETER, key_in

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
HOME_VARIABLE = "CV_CONTROL_DIR"
DEFAULT_HOME = Path.home() / ".cv-forge" / "control"
# Claude Code would take these before the person's own login, and bill them.
_OTHER_LOGINS = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
)
SECONDS_TO_CLOSE = 5


class AlreadyRunningError(RuntimeError):
    """Another control center works in the same folder."""


def home_folder() -> Path:
    """Where offers and drafts are kept: private, so outside any repository."""
    return Path(os.environ.get(HOME_VARIABLE) or DEFAULT_HOME)


@contextmanager
def only_one_in(home: Path) -> Iterator[None]:
    """Hold *home* for this program: two would not hear of each other's changes.

    The system lets go of the lock when the program ends, however it ends.
    """
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (home / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise AlreadyRunningError(
                f"a control center is already running on {home}"
            ) from error
        yield


def assemble(
    home: Path,
    catalogue: Catalogue,
    agent: Agent,
    publisher: Publisher,
    boards: Boards,
) -> ControlCenter:
    bell = Bell()
    store = Store(home / "control.db")
    board = Board(store, catalogue, ApprovedFiles(home / "approved"), bell)
    turns = Turns(board, agent, bell)
    shelf = Shelf(store, catalogue, bell)
    reader = Reader(shelf, agent, bell)
    gaps = Ledger(store, board, shelf, bell)
    return ControlCenter(
        board=board,
        turns=turns,
        publishing=Publishing(board, publisher),
        finder=Finder(
            shelf=shelf,
            lookout=Lookout(shelf, KeptBoards(boards, home / "boards"), bell),
            reader=reader,
            board=board,
            turns=turns,
        ),
        gaps=gaps,
        sorter=Sorter(
            gaps, agent, bell, lambda: reader.under_way + turns.under_way > 0
        ),
        bell=bell,
    )


def run(
    catalogue: Catalogue, *, port: int, model: str | None, open_browser: bool
) -> None:
    """Serve until interrupted. Raises `AlreadyRunningError`."""
    home = home_folder()
    with only_one_in(home):
        _serve(home, catalogue, port=port, model=model, open_browser=open_browser)


def _serve(
    home: Path,
    catalogue: Catalogue,
    *,
    port: int,
    model: str | None,
    open_browser: bool,
) -> None:
    # Taken out of the environment, so that no program started from here but
    # `wasmer` itself is handed the token.
    token = os.environ.pop("WASMER_TOKEN", None)
    for name in _OTHER_LOGINS:
        os.environ.pop(name, None)
    center = assemble(
        home,
        catalogue,
        ClaudeAgent(home / "agent", model),
        WasmerPublisher(token=token),
        HttpBoards(),
    )
    key = key_in(home / "key")
    hosts = frozenset({f"{HOST}:{port}", f"localhost:{port}"})
    address = f"http://{HOST}:{port}/?{KEY_PARAMETER}={key}"
    print(f"CV control center: {address}", flush=True)
    if open_browser:
        threading.Timer(1, webbrowser.open, [address]).start()
    config = uvicorn.Config(
        create_app(center, key=key, hosts=hosts),
        host=HOST,
        port=port,
        log_level="warning",
        timeout_graceful_shutdown=SECONDS_TO_CLOSE,
    )
    with suppress(KeyboardInterrupt):
        ControlServer(config, center.bell).run()


class ControlServer(uvicorn.Server):
    """Ends the open pages' streams first: a server waits for its connections."""

    def __init__(self, config: uvicorn.Config, bell: Bell) -> None:
        super().__init__(config)
        self._bell = bell

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        self._bell.close()
        await super().shutdown(sockets)
