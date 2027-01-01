"""Everything the page can ask about the gaps, parsed here and nowhere else."""

from __future__ import annotations

from typing import Annotated, Literal, assert_never

from pydantic import Field, TypeAdapter

from cv_forge.control.finder.finder import Finder
from cv_forge.control.gaps.ledger import Ledger
from cv_forge.control.gaps.sorter import Sorter
from cv_forge.control.gaps.topic import Answer
from cv_forge.control.offer import Frozen


class GiveAnswer(Frozen):
    do: Literal["answer"]
    topic: str
    # None takes an answer back.
    answer: Answer | None


class ReadAgain(Frozen):
    do: Literal["read_again"]
    topic: str


class SortAnew(Frozen):
    do: Literal["sort_anew"]


class StopSorting(Frozen):
    do: Literal["stop_sorting"]


GapCommand = Annotated[
    GiveAnswer | ReadAgain | SortAnew | StopSorting, Field(discriminator="do")
]
GAP_COMMAND: TypeAdapter[GapCommand] = TypeAdapter(GapCommand)


def carry_out_on_gaps(
    command: GapCommand, ledger: Ledger, sorter: Sorter, finder: Finder
) -> None:
    match command:
        case GiveAnswer(topic=topic, answer=answer):
            ledger.answer(topic, answer)
        case ReadAgain(topic=topic):
            asking = (point.offer for point in ledger.topic(topic).points)
            finder.read_again(dict.fromkeys(asking))
        case SortAnew():
            sorter.sort_anew()
        case StopSorting():
            sorter.stop()
        case _:
            assert_never(command)
