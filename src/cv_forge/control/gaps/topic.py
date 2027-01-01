"""One gap, however many offers ask for it and in whatever words."""

from __future__ import annotations

from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from cv_forge.control.offer import Frozen, Name

LONGEST_ANSWER = 2_000


class Point(Frozen):
    """Where a gap was read: the id of the find, and the words of its offer."""

    offer: str
    quote: str


class Plan(StrEnum):
    """What the person means to do about a gap."""

    # They have done it, and the CV data does not say so yet.
    ADD = "add"
    LEARN = "learn"
    LEAVE = "leave"


class Answer(Frozen):
    plan: Plan
    # What they did, in their own words: the CV data needs to be told.
    words: str = Field(default="", max_length=LONGEST_ANSWER)

    @model_validator(mode="after")
    def _says_what_was_done(self) -> Self:
        if (self.plan is Plan.ADD) != bool(self.words.strip()):
            raise ValueError("say what you did when you want it added, and only then")
        return self


class Topic(Frozen):
    name: Name
    points: tuple[Point, ...] = ()
    answer: Answer | None = None

    @property
    def id(self) -> str:
        return topic_id(self.name)


class Topics(Frozen):
    """Every topic that was made or answered, as it is kept."""

    topics: tuple[Topic, ...] = ()

    @model_validator(mode="after")
    def _each_name_and_point_once(self) -> Self:
        names = [topic.id for topic in self.topics]
        points = [point for topic in self.topics for point in topic.points]
        for listed in (names, points):
            if len(frozenset(listed)) < len(listed):
                raise ValueError("a topic has a name of its own, and a point one topic")
        return self


def topic_id(name: str) -> str:
    """Two names that differ in capitals and spaces only are one topic."""
    return " ".join(name.casefold().split())
