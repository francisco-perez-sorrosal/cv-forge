"""The three things the agent can do, all of them inside the control center.

None reaches the network, a file or another program. The agent can write a CV
and put the last step in front of the person; it cannot send or publish.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from cv_forge.control.agent.port import Reply, Tool
from cv_forge.control.agent.prompt import describe_cv
from cv_forge.control.board import Board, Refused
from cv_forge.control.conversation import Author, HandOver
from cv_forge.control.offer import (
    MOST_REQUIREMENTS,
    Coverage,
    Name,
    Need,
    Requirement,
)
from cv_forge.control.press import Unprintable
from cv_forge.control.tailored import Edit, missing_roles
from cv_forge.typeset.two_page import Layout

LONGEST_QUOTE = 300
LONGEST_AREA = 48
LONGEST_MISSING = 120
LONGEST_TOPIC = 48
MOST_EVIDENCE = 5


class _Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReadRequirement(_Arguments):
    quote: str = Field(
        max_length=LONGEST_QUOTE,
        description="At most 20 words copied exactly from the offer, in one piece.",
    )
    area: str = Field(
        max_length=LONGEST_AREA,
        description="A name for it in 2 to 4 words, in the offer's own terms: "
        "'Agent evaluation', 'Python in production'. Each names one thing.",
    )
    need: Need = Field(
        description="must: the offer requires it, or it is the work itself. "
        "plus: nice to have, preferred, a bonus."
    )
    coverage: Coverage = Field(
        description="yes: the CV data shows all of it. partly: something close, or "
        "a part. no: nothing."
    )
    evidence: list[str] = Field(
        max_length=MOST_EVIDENCE,
        description="Ids of the statements or facts that show it, strongest first. "
        "Prefer what was done to a list of skills. Empty when no.",
    )
    missing: str = Field(
        default="",
        max_length=LONGEST_MISSING,
        description="When partly: what the CV data lacks, in at most 10 words, "
        "such as 'No reinforcement learning'. Otherwise ''.",
    )

    def kept(self) -> Requirement:
        """The same in the board's words. Raises `ValueError`."""
        return Requirement.model_validate(self.model_dump())


class ReadPosting(_Arguments):
    requirements: list[ReadRequirement] = Field(
        min_length=1,
        max_length=MOST_REQUIREMENTS,
        description="What the offer asks for, most important first. Leave out what "
        "every offer says: communication, passion, the right to work.",
    )


class ReadOffer(ReadPosting):
    company: str
    title: str = Field(description="The job title, as the offer writes it.")
    place: str = Field(description="Where the job is, or '' if the offer is silent.")


class SortedTopic(_Arguments):
    name: Name = Field(
        max_length=LONGEST_TOPIC,
        description="What is missing, in 1 to 4 words.",
    )
    gaps: list[int] = Field(min_length=1, description="The numbers of its gaps.")


class SortGaps(_Arguments):
    topics: list[SortedTopic] = Field(min_length=1)


class PickedStatement(_Arguments):
    id: str
    why: str = Field(
        default="", description="At most 12 words, for the person. Never printed."
    )


class CitedSentence(_Arguments):
    text: str
    cites: list[str] = Field(
        min_length=1,
        description="Ids of the statements or facts this sentence rests on.",
    )


class SkillsLine(_Arguments):
    label: str = Field(description="One of the labels in the CV data.")
    keywords: list[str] = Field(min_length=1, description="Skills in the CV data.")


class WriteCv(_Arguments):
    """Only the parts to change. A list replaces the whole list there was."""

    because: str = Field(
        description="What this change does, for the person, in at most 12 words."
    )
    picks: list[PickedStatement] | None = Field(
        default=None,
        min_length=1,
        description="Every statement of the CV. Within a job, strongest first; "
        "jobs are put in order of date for you.",
    )
    named: list[str] | None = Field(
        default=None,
        description="Ids among the picks that make no sense without the name of "
        "their project, which is then printed before them.",
    )
    summary: list[CitedSentence] | None = Field(default=None, min_length=1)
    bold: list[str] | None = Field(
        default=None,
        description="Up to 14 short phrases to print bold, copied exactly from "
        "the picks or the summary: results and what this offer asks for.",
    )
    skills: list[SkillsLine] | None = None
    patents: list[str] | None = None
    publications: list[str] | None = None
    education: list[str] | None = None
    layout: Layout | None = Field(
        default=None, description="typst unless the person asks for latex."
    )


class ProposeHandOver(_Arguments):
    way: HandOver = Field(
        description="files: a PDF to send. private_link: a page only people with "
        "the link can find. public_link: a page anybody and search engines can."
    )


class Workbench:
    """The tools of one turn, which remember the version the agent last saw."""

    def __init__(self, board: Board, desk_id: str) -> None:
        self._board = board
        self._desk_id = desk_id
        self._seen = board.desk(desk_id).current

    def tools(self) -> Sequence[Tool[Any]]:
        return (
            Tool(
                name="read_offer",
                description="Record who offers the job and what the offer asks "
                "for. The person then marks what decides it.",
                arguments=ReadOffer,
                run=self._read_offer,
                doing="Reading the offer",
            ),
            Tool(
                name="write_cv",
                description="Change the CV. Leave out the parts that stay. It is "
                "checked and set in type; a change that breaks a rule or does "
                "not fit two pages is refused, with the reason, and nothing is "
                "saved.",
                arguments=WriteCv,
                run=self._write_cv,
                doing="Writing your CV",
            ),
            Tool(
                name="propose_hand_over",
                description="Show the person the last step: files to send, or a "
                "link. You cannot send or publish anything; they do it there.",
                arguments=ProposeHandOver,
                run=self._propose_hand_over,
                doing="Preparing the last step",
            ),
        )

    async def _read_offer(self, read: ReadOffer) -> Reply:
        try:
            self._board.read_offer(
                self._desk_id,
                tuple(asked.kept() for asked in read.requirements),
                company=read.company,
                title=read.title,
                place=read.place,
            )
        except (Refused, ValueError) as error:
            return Reply(f"Not recorded: {error}", is_refusal=True)
        return Reply("Recorded. The person sees the list and can mark it.")

    async def _write_cv(self, wanted: WriteCv) -> Reply:
        if moved := self._moved_on():
            return moved
        edit = _edit(wanted)
        try:
            draft = self._board.draft(self._desk_id, edit, on=self._seen)
            made = await self._board.proof(draft)
            if isinstance(made, Unprintable):
                return Reply(f"Not saved: {made.reason}", is_refusal=True)
            # Setting the type took a moment, in which the person may have acted.
            if moved := self._moved_on():
                return moved
            self._board.change(
                self._desk_id,
                edit,
                Author.CLAUDE,
                on=self._seen,
                because=wanted.because,
            )
        except Refused as error:
            return Reply(f"Not saved: {error}", is_refusal=True)
        self._seen = self._board.desk(self._desk_id).current
        size = made.typeset.type_size
        return Reply(f"Saved. Two pages at {size} pt.{self._gaps()}")

    def _moved_on(self) -> Reply | None:
        """A refusal with the CV as it is now, if the person changed it."""
        current = self._board.desk(self._desk_id).current
        if current == self._seen:
            return None
        self._seen = current
        return Reply(
            "Not saved: the person changed the CV while you were writing. Keep "
            "their change and try again. The CV is now:\n"
            + describe_cv(self._board.cv(self._desk_id), self._board.catalogue),
            is_refusal=True,
        )

    def _gaps(self) -> str:
        catalogue = self._board.catalogue
        missing = missing_roles(self._board.cv(self._desk_id), catalogue)
        if not missing:
            return ""
        jobs = ", ".join(
            f"{catalogue.roles[r].title}, {catalogue.roles[r].employer}"
            for r in missing
        )
        return f" These jobs are left out, which can look like a gap: {jobs}."

    async def _propose_hand_over(self, proposed: ProposeHandOver) -> Reply:
        self._board.offer_hand_over(self._desk_id, proposed.way)
        desk = self._board.desk(self._desk_id)
        waiting = self._board.unvouched(desk, self._board.cv(self._desk_id))
        if waiting:
            return Reply(
                f"Shown. Before that the person has {len(waiting)} sentences of "
                "the summary to confirm; the step leads them through it."
            )
        return Reply("Shown. The person takes it from there.")


def _edit(wanted: WriteCv) -> Edit:
    """The same change in the board's words. Both say what a part may hold."""
    parts = wanted.model_dump(exclude_none=True, exclude={"because"})
    if picks := parts.get("picks"):
        parts["picks"] = [pick["id"] for pick in picks]
        parts["reasons"] = {pick["id"]: pick["why"] for pick in picks if pick["why"]}
    return Edit.model_validate(parts)
