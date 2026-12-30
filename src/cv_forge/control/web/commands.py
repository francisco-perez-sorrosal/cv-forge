"""Everything the page can ask for, parsed here and nowhere else."""

from __future__ import annotations

from typing import Annotated, Literal, assert_never

from pydantic import Field, TypeAdapter

from cv_forge.control.board import Board
from cv_forge.control.conversation import Author
from cv_forge.control.links import Visibility
from cv_forge.control.offer import Frozen
from cv_forge.control.publishing import Publishing
from cv_forge.control.tailored import Edit
from cv_forge.control.turns import Turns

LONGEST_OFFER = 60_000
LONGEST_MESSAGE = 8_000


class AddOffer(Frozen):
    text: str = Field(max_length=LONGEST_OFFER)
    url: str = Field(default="", max_length=2_000)


# --- The conversation ---


class Say(Frozen):
    do: Literal["say"]
    text: str = Field(max_length=LONGEST_MESSAGE)
    about: str | None = None


class TryAgain(Frozen):
    do: Literal["try_again"]


class Stop(Frozen):
    do: Literal["stop"]


# --- The offer ---


class Decide(Frozen):
    do: Literal["decide"]
    quotes: tuple[str, ...]


class Settle(Frozen):
    do: Literal["settle"]
    quote: str
    settled: bool


class Archive(Frozen):
    do: Literal["archive"]
    archived: bool


# --- The CV ---


class Change(Frozen):
    do: Literal["change"]
    on: int
    edit: Edit


class Undo(Frozen):
    do: Literal["undo"]
    on: int


class Redo(Frozen):
    do: Literal["redo"]
    on: int


class TypesetAgain(Frozen):
    do: Literal["typeset_again"]


# --- The last step ---


class Vouch(Frozen):
    do: Literal["vouch"]
    sentence: str
    vouched: bool


class Approve(Frozen):
    do: Literal["approve"]
    revision: int


class Publish(Frozen):
    do: Literal["publish"]
    visibility: Visibility
    name: str = Field(default="", max_length=80)


class UpdateLink(Frozen):
    do: Literal["update_link"]
    app: str


class Withdraw(Frozen):
    do: Literal["withdraw"]
    app: str


class MarkApplied(Frozen):
    do: Literal["mark_applied"]
    applied: bool


Command = Annotated[
    Say
    | TryAgain
    | Stop
    | Decide
    | Settle
    | Archive
    | Change
    | Undo
    | Redo
    | TypesetAgain
    | Vouch
    | Approve
    | Publish
    | UpdateLink
    | Withdraw
    | MarkApplied,
    Field(discriminator="do"),
]
COMMAND: TypeAdapter[Command] = TypeAdapter(Command)


async def carry_out(
    command: Command, desk_id: str, board: Board, turns: Turns, publishing: Publishing
) -> None:
    match command:
        case Say(text=text, about=about):
            turns.say(desk_id, text, about)
        case TryAgain():
            turns.again(desk_id)
        case Stop():
            turns.stop(desk_id)
        case Decide(quotes=quotes):
            board.decide(desk_id, quotes)
        case Settle(quote=quote, settled=settled):
            board.settle(desk_id, quote, settled=settled)
        case Archive(archived=archived):
            board.archive(desk_id, archived=archived)
        case Change(on=on, edit=edit):
            board.change(desk_id, edit, Author.YOU, on=on)
        case Undo(on=on):
            board.undo(desk_id, on=on)
        case Redo(on=on):
            board.redo(desk_id, on=on)
        case TypesetAgain():
            await board.try_proof_again(desk_id)
        case Vouch(sentence=sentence, vouched=vouched):
            board.vouch(desk_id, sentence, vouched=vouched)
        case Approve(revision=revision):
            await board.approve(desk_id, revision)
        case Publish(visibility=visibility, name=name):
            await publishing.publish(desk_id, visibility, name)
        case UpdateLink(app=app):
            publishing.update(desk_id, app)
        case Withdraw(app=app):
            await publishing.withdraw(desk_id, app)
        case MarkApplied(applied=applied):
            board.mark_applied(desk_id, applied=applied)
        case _:
            assert_never(command)
