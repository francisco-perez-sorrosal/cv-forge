"""A posting the finder brought, and what became of it."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from cv_forge.control.finder.criteria import Criteria, Words
from cv_forge.control.finder.posting import Posting
from cv_forge.control.finder.sources import Source
from cv_forge.control.offer import Frozen, Requirement

MOST_SOURCES = 200


class Standing(StrEnum):
    """What the person decided about a posting."""

    # Nothing yet: it goes with its board.
    OPEN = "open"
    # It is one of the person's own from here on.
    KEPT = "kept"
    DISMISSED = "dismissed"
    # There is a CV for it: it is an offer on the board now.
    TAKEN = "taken"


class Find(Frozen):
    posting: Posting
    found_at: datetime
    standing: Standing = Standing.OPEN
    # What Claude read in it. A posting that was read asks for something.
    requirements: tuple[Requirement, ...] = ()
    # Whether its company changed the words that a reading rested on.
    is_reworded: bool = False
    desk: str | None = None
    # When the person last decided about it.
    decided_at: datetime | None = None
    # When its board stopped listing it.
    gone_at: datetime | None = None

    @model_validator(mode="after")
    def _taken_to_a_desk(self) -> Self:
        if (self.standing is Standing.TAKEN) != (self.desk is not None):
            raise ValueError("a posting has a desk when it is taken, and only then")
        return self

    @model_validator(mode="after")
    def _chosen_before_it_is_read(self) -> Self:
        if self.is_read and self.standing is Standing.OPEN:
            raise ValueError("a posting is read once the person chose it")
        return self

    @property
    def is_read(self) -> bool:
        return bool(self.requirements)

    @property
    def is_decided(self) -> bool:
        """Whether the person did anything with it: it then outlives its board."""
        return self.standing is not Standing.OPEN

    @property
    def since(self) -> date:
        """The day it was posted, or the day it came when nobody says."""
        return self.posting.posted_on or self.found_at.date()


class Search(Frozen):
    """What to look for, and on whose boards."""

    criteria: Criteria = Criteria()
    # What the work should be about. It orders the offers and hides none.
    focus: Words = (
        "agent",
        "agentic",
        "harness",
        "coding agent",
        "agent memory",
        "LLM",
        "language model",
        "evaluation",
        "eval",
        "retrieval",
        "knowledge graph",
        "fine-tuning",
        "research engineer",
        "applied AI",
        "developer tools",
    )
    sources: tuple[Source, ...] = Field(default=(), max_length=MOST_SOURCES)

    @model_validator(mode="after")
    def _each_board_once(self) -> Self:
        ids = [source.id.lower() for source in self.sources]
        if len(frozenset(ids)) < len(ids):
            raise ValueError("this board is on the list already")
        return self


class Looked(Frozen):
    """How the last look at the boards went."""

    # When the oldest answer used was given, which may be before the look.
    at: datetime
    # The boards that gave nothing, by source, and why.
    troubles: Mapping[str, str] = {}
