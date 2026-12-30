"""Everything the page can ask of the finder, parsed here and nowhere else."""

from __future__ import annotations

from typing import Annotated, Any, Literal, assert_never

from pydantic import Field, TypeAdapter

from cv_forge.control.board import Refused
from cv_forge.control.finder.criteria import Criteria, Words
from cv_forge.control.finder.find import Search, Standing
from cv_forge.control.finder.finder import Finder
from cv_forge.control.finder.sources import source_at
from cv_forge.control.offer import Frozen

LONGEST_OFFER = 60_000


class AddOffer(Frozen):
    text: str = Field(max_length=LONGEST_OFFER)
    # Its link, or who told the person of it.
    whence: str = Field(default="", max_length=2_000)


# --- About one posting ---


class Put(Frozen):
    do: Literal["put"]
    standing: Literal[Standing.OPEN, Standing.KEPT, Standing.DISMISSED]


class Take(Frozen):
    do: Literal["take"]


FindCommand = Annotated[Put | Take, Field(discriminator="do")]
FIND_COMMAND: TypeAdapter[FindCommand] = TypeAdapter(FindCommand)


# --- About all of them ---


class Look(Frozen):
    do: Literal["look"]


class Read(Frozen):
    do: Literal["read"]
    ids: tuple[str, ...] = Field(min_length=1, max_length=50)


class StopReading(Frozen):
    do: Literal["stop_reading"]


class ChangeSearch(Frozen):
    do: Literal["change_search"]
    criteria: Criteria
    focus: Words


class AddBoard(Frozen):
    do: Literal["add_board"]
    link: str = Field(max_length=2_000)
    company: str = Field(default="", max_length=80)


class RemoveBoard(Frozen):
    do: Literal["remove_board"]
    id: str


FinderCommand = Annotated[
    Look | Read | StopReading | ChangeSearch | AddBoard | RemoveBoard,
    Field(discriminator="do"),
]
FINDER_COMMAND: TypeAdapter[FinderCommand] = TypeAdapter(FinderCommand)


def carry_out_on(command: FindCommand, find_id: str, finder: Finder) -> dict[str, Any]:
    match command:
        case Put(standing=standing):
            finder.put(find_id, standing)
        case Take():
            return {"desk": finder.take(find_id)}
        case _:
            assert_never(command)
    return {"done": True}


async def carry_out_for_all(command: FinderCommand, finder: Finder) -> None:
    match command:
        case Look():
            finder.lookout.look()
        case Read(ids=ids):
            finder.reader.read(ids)
        case StopReading():
            finder.reader.stop()
        case ChangeSearch(criteria=criteria, focus=focus):
            sources = finder.shelf.search.sources
            await finder.change_search(
                Search(criteria=criteria, focus=focus, sources=sources)
            )
        case AddBoard(link=link, company=company):
            try:
                source = source_at(link, company)
            except ValueError as error:
                raise Refused(_said(error)) from error
            await finder.add_board(source)
        case RemoveBoard(id=board):
            await finder.remove_board(board)
        case _:
            assert_never(command)


def _said(error: ValueError) -> str:
    """The reason itself, when a model wrapped it in a report of its own."""
    return str(error) if type(error) is ValueError else "This link has no company."
