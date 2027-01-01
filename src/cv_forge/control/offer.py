"""A job offer, and what the agent and the person read in it."""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

MOST_DECISIVE = 3
_SPACE = re.compile(r"\s+")


def _on_one_line(given: object) -> object:
    return " ".join(given.split()) if isinstance(given, str) else given


# What a thing is called. A name of several lines could pass for more than one.
Name = Annotated[str, Field(min_length=1), BeforeValidator(_on_one_line)]


class Frozen(BaseModel):
    """A value: never changed, only replaced. A misspelt field is an error."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Offer(Frozen):
    """A posting as it was when it was added. The agent may name what it is."""

    id: str
    text: str = Field(min_length=1)
    url: str = ""
    company: str = ""
    title: str = ""
    place: str = ""
    added_at: datetime

    @property
    def name(self) -> str:
        return ", ".join(filter(None, (self.title, self.company))) or "New offer"


class Coverage(StrEnum):
    """How far the CV data answers a requirement."""

    YES = "yes"
    PARTLY = "partly"
    NO = "no"


# What one reading may record: more would not fit in one look.
MOST_REQUIREMENTS = 10


class Need(StrEnum):
    """How much the offer wants it."""

    MUST = "must"
    PLUS = "plus"


class Requirement(Frozen):
    """Something the offer asks for, in its own words, and what answers it."""

    quote: str = Field(min_length=1)
    # A name for it, short enough for a drawing.
    area: Name
    need: Need = Need.MUST
    coverage: Coverage
    evidence: tuple[str, ...] = ()
    # What the CV data lacks when it answers only in part.
    missing: str = ""

    @model_validator(mode="after")
    def _covered_by_something(self) -> Self:
        if (self.coverage is Coverage.NO) == bool(self.evidence):
            raise ValueError(
                "a requirement is covered by evidence, or has coverage 'no' and none"
            )
        return self


def is_quoted(words: str, text: str) -> bool:
    """Whether *text* says *words*, whatever the spacing and capitals."""
    return bool(words.strip()) and _plain(words) in _plain(text)


def _plain(text: str) -> str:
    curly = text.translate(str.maketrans("‘’“”", "''\"\""))
    return _SPACE.sub(" ", curly).strip().casefold()
