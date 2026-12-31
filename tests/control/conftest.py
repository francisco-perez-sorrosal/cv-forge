"""Every test here runs without a browser, a network, an agent or a compiler."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from cv_forge.control import press
from cv_forge.control.board import Board
from cv_forge.control.catalogue import Catalogue
from cv_forge.control.finder.find import Search
from cv_forge.control.finder.finder import Finder
from cv_forge.control.web.app import ControlCenter
from tests.support.control_center import (
    StandInBoards,
    control_center,
    desk_for,
    typeset_without_a_program,
)
from tests.support.finding import ACME, TODAY, ticking
from tests.support.job_boards import ashby, ashby_job


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def _no_compiler(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(press, "typeset_two_page", typeset_without_a_program)


@pytest.fixture
def boards() -> StandInBoards:
    return StandInBoards(acme=ashby(ashby_job("one"), ashby_job("two")))


@pytest.fixture
def center(tmp_path: Path, boards: StandInBoards) -> ControlCenter:
    return control_center(tmp_path, boards=boards)


@pytest.fixture
async def finder(center: ControlCenter) -> AsyncIterator[Finder]:
    """A finder that looks at one board and has not looked yet."""
    center.finder.shelf._now = ticking(TODAY)
    center.finder.shelf.change_search(Search(sources=(ACME,)))
    yield center.finder
    await center.finder.close()


@pytest.fixture
def board(center: ControlCenter) -> Board:
    return center.board


@pytest.fixture
def catalogue(board: Board) -> Catalogue:
    return board.catalogue


@pytest.fixture
def desk(center: ControlCenter) -> str:
    return desk_for(center, whence="https://acme.example/job")
