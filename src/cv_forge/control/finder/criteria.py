"""What the person looks for, in words they can read and change."""

from __future__ import annotations

import re
from functools import cached_property
from typing import Annotated, Protocol

from pydantic import Field, StringConstraints

from cv_forge.control.offer import Frozen

MOST_WORDS = 80
Word = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
Words = Annotated[tuple[Word, ...], Field(max_length=MOST_WORDS)]

_TITLES = (
    "engineer",
    "technical staff",
    "researcher",
    "scientist",
    "developer",
    "architect",
)
_NOT_TITLES = (
    "sales",
    "solution",
    "account",
    "recruiter",
    "marketing",
    "counsel",
    "intern",
    "internship",
    "new grad",
    "university",
    "junior",
    "technician",
    "electrical",
    "mechanical",
    "hardware",
    "facilities",
    "construction",
    "customer",
    "support",
    "success",
    "field",
    "designer",
    "network",
)
_PLACES = (
    "San Francisco",
    "SF",
    "Bay Area",
    "Palo Alto",
    "Mountain View",
    "Sunnyvale",
    "San Jose",
    "Santa Clara",
    "Menlo Park",
    "Redwood City",
    "San Mateo",
    "Foster City",
    "Oakland",
    "Berkeley",
    "Burlingame",
    "Cupertino",
    "Fremont",
    "Emeryville",
    "San Carlos",
)
# Where a remote job may be done from, to count as one in the United States.
_UNITED_STATES = ("US", "USA", "United States", "North America", "California")
# California, but not the Canada of "Vancouver, BC, CA".
_CA = re.compile(r"(?<!\b[A-Z]{2}, )\bCA\b")


class Job(Protocol):
    """What is known of a job before anybody reads it."""

    @property
    def title(self) -> str: ...
    @property
    def places(self) -> tuple[str, ...]: ...
    @property
    def is_remote(self) -> bool: ...


class Criteria(Frozen):
    titles: Words = _TITLES
    not_titles: Words = _NOT_TITLES
    places: Words = _PLACES
    # Remote jobs in the United States as well.
    remote: bool = True

    def wants(self, job: Job) -> bool:
        if not self._titles.search(job.title):
            return False
        if self._not_titles.search(job.title):
            return False
        where = " | ".join(job.places)
        if self._places.search(where):
            return True
        return self.remote and job.is_remote and _is_in_the_us(where)

    def place_of(self, job: Job) -> str:
        """Where the job is, as far as the person cares: a place looked for."""
        near = filter(self._places.search, job.places)
        elsewhere = "Remote" if job.is_remote else ""
        return next(near, elsewhere or next(iter(job.places), ""))

    @cached_property
    def _titles(self) -> re.Pattern[str]:
        return _any_of(self.titles)

    @cached_property
    def _not_titles(self) -> re.Pattern[str]:
        return _any_of(self.not_titles)

    @cached_property
    def _places(self) -> re.Pattern[str]:
        return _any_of(self.places)


def _any_of(words: tuple[str, ...]) -> re.Pattern[str]:
    """Any of *words*, whole, in the singular or the plural."""
    if not words:
        return re.compile(r"(?!)")  # Nothing matches it.
    either = "|".join(re.escape(word) for word in words)
    return re.compile(rf"(?<!\w)(?:{either})s?(?!\w)", re.IGNORECASE)


_US = _any_of(_UNITED_STATES)


def _is_in_the_us(where: str) -> bool:
    """A place that is nothing but "Remote" is taken at its word."""
    named = _US.search(where) or _CA.search(where)
    return bool(named) or where.strip().lower() in ("", "remote")
