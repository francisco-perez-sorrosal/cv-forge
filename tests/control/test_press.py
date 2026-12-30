"""Setting CVs in type without holding anybody up."""

from __future__ import annotations

import pytest

from cv_forge.control import press
from cv_forge.control.press import KEPT, Press, Proof, Unprintable
from cv_forge.typeset.two_page import Layout, TypesettingError
from tests.support.control_center import TOO_LONG, typeset_without_a_program

pytestmark = pytest.mark.anyio


@pytest.fixture
def made(monkeypatch) -> list:
    """What was typeset, in order."""
    contents: list = []

    def typeset(content, layout):
        contents.append((content["name"], layout))
        return typeset_without_a_program(content, layout)

    monkeypatch.setattr(press, "typeset_two_page", typeset)
    return contents


async def test_the_same_cv_is_set_once_and_each_layout_apart(made):
    machine = Press(when_made=lambda: None)
    for layout in (Layout.TYPST, Layout.TYPST, Layout.LATEX):
        assert isinstance(await machine.proof({"name": "Ana"}, layout), Proof)
    assert made == [("Ana", "typst"), ("Ana", "latex")]


async def test_peeking_starts_the_work_and_tells_when_it_is_done(made):
    rings: list[int] = []
    machine = Press(when_made=lambda: rings.append(1))
    assert machine.peek({"name": "Ana"}, Layout.TYPST) is None
    proof = await machine.proof({"name": "Ana"}, Layout.TYPST)
    assert machine.peek({"name": "Ana"}, Layout.TYPST) is proof
    assert (len(rings), len(made)) == (1, 1)


async def test_only_a_failure_of_the_machine_is_tried_again(monkeypatch):
    tries: list[str] = []

    def typeset(content, layout):
        tries.append(content["name"])
        if len(tries) == 1:
            raise TypesettingError("typst is not installed")
        return typeset_without_a_program(content, layout)

    monkeypatch.setattr(press, "typeset_two_page", typeset)
    machine = Press(when_made=lambda: None)
    first = await machine.proof({"name": "Ana"}, Layout.TYPST)
    assert first == Unprintable("typst is not installed")
    assert machine.peek({"name": "Ana"}, Layout.TYPST) is first
    assert isinstance(await machine.proof({"name": "Ana"}, Layout.TYPST), Proof)
    for _ in range(2):
        long = await machine.proof({"name": TOO_LONG}, Layout.TYPST)
        assert long.too_long
    assert tries == ["Ana", "Ana", TOO_LONG]


async def test_old_proofs_are_let_go(made):
    machine = Press(when_made=lambda: None)
    first = await machine.proof({"name": "0"}, Layout.TYPST)
    for number in range(1, KEPT + 1):
        await machine.proof({"name": str(number)}, Layout.TYPST)
    assert machine.page(first.digest, 1) is None


async def test_an_unforeseen_failure_is_told_and_tried_again(monkeypatch):
    """Kept in the task, it would come up again at every look at the CV."""
    failures = [OSError(28, "No space left on device")]

    def typeset(content, layout):
        if failures:
            raise failures.pop()
        return typeset_without_a_program(content, layout)

    monkeypatch.setattr(press, "typeset_two_page", typeset)
    machine = Press(when_made=lambda: None)
    first = await machine.proof({"name": "Ana"}, Layout.TYPST)
    assert "No space left" in first.reason
    assert machine.peek({"name": "Ana"}, Layout.TYPST) is first
    assert isinstance(await machine.proof({"name": "Ana"}, Layout.TYPST), Proof)
