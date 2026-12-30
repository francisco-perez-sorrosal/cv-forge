"""Every test here runs without a browser, a network, an agent or a compiler."""

from __future__ import annotations

from pathlib import Path

import pytest

from cv_forge.control import press
from cv_forge.control.board import Board
from cv_forge.control.catalogue import Catalogue
from cv_forge.control.web.app import ControlCenter
from tests.support.control_center import (
    OFFER,
    control_center,
    typeset_without_a_program,
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def _no_compiler(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(press, "typeset_two_page", typeset_without_a_program)


@pytest.fixture
def center(tmp_path: Path) -> ControlCenter:
    return control_center(tmp_path)


@pytest.fixture
def board(center: ControlCenter) -> Board:
    return center.board


@pytest.fixture
def catalogue(board: Board) -> Catalogue:
    return board.catalogue


@pytest.fixture
def desk(board: Board) -> str:
    return board.add_offer(OFFER, "https://acme.example/job").offer.id
