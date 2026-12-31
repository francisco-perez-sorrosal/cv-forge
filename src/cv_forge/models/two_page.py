"""What the two-page CV says: picks from the resume, in the order they print.

The spec holds no career facts of its own. Every statement, paper, patent,
degree and keyword is named here and read from the resume, so a pick that
stops matching the data is an error and never an old sentence in print. The
summary is the one text written for this document.
"""

from __future__ import annotations

from typing import Self

from pydantic import ConfigDict, Field, model_validator

from cv_forge.models.base import CvModel, EntryId


class _Strict(CvModel):
    """A misspelt field is an error: it would silently drop a pick."""

    model_config = ConfigDict(extra="forbid")


class Statement(_Strict):
    """One sentence, achievement or highlight, named by how it begins."""

    source: EntryId = Field(
        alias="from", description="Id of the project or role that states it"
    )
    begins: str = Field(
        min_length=1,
        description="Its opening words, enough to tell it from the entry's others",
    )
    named: bool = Field(
        False, description="Print the project's name first, for a result that needs it"
    )


class ProjectPick(_Strict):
    """A project told in some of its statements, named by how each begins."""

    project: EntryId
    begins: list[str] = Field(min_length=1)


class RolePick(_Strict):
    """A role with either picked statements or projects under it.

    A project named by its id alone is told whole.
    """

    role: EntryId
    statements: list[Statement] = []
    projects: list[EntryId | ProjectPick] = []

    @model_validator(mode="after")
    def _one_kind_of_content(self) -> Self:
        if bool(self.statements) == bool(self.projects):
            raise ValueError("a role takes either statements or projects")
        return self


class EarlierRole(_Strict):
    """An older role, told in one statement."""

    role: EntryId
    statement: Statement


class SkillLine(_Strict):
    """A line of skills. Each keyword must be one the resume lists."""

    label: str
    keywords: list[str] = Field(min_length=1)


class Emphasis(_Strict):
    """Phrases to set apart wherever they print. Percentages are always bold."""

    bold: list[str] = []
    italic: list[str] = []


class TwoPageSpec(_Strict):
    """The content of the two-page CV."""

    summary: str = Field(description="The opening, written for this document")
    emphasis: Emphasis = Emphasis()
    experience: list[RolePick] = Field(min_length=1)
    earlier: list[EarlierRole] = []
    patents: list[EntryId] = []
    publications: list[EntryId] = []
    skills: list[SkillLine] = []
    education: list[EntryId] = []

    @property
    def roles(self) -> list[EntryId]:
        """Every role told, first those told in full."""
        full, in_a_line = self.experience, self.earlier
        return [*(pick.role for pick in full), *(pick.role for pick in in_a_line)]
