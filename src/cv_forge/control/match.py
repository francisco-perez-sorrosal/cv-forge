"""What an offer asks for against what the CV shows, worked out from a reading.

The reading says which statements answer what. Everything else here follows
from it: which work those come from, what to lead with, how offers compare.
The one figure is worked out here from the reading; no agent is asked for it.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass

from cv_forge.control.catalogue import Catalogue
from cv_forge.control.exhibits import Exhibit, Exhibits
from cv_forge.control.offer import Coverage, Need, Requirement, is_quoted

_WORTH = {Coverage.YES: 1.0, Coverage.PARTLY: 0.5, Coverage.NO: 0.0}
_WEIGHT = {Need.MUST: 2, Need.PLUS: 1}
_MOST_LEADS = 2


@dataclass(frozen=True, slots=True)
class Answering:
    """An exhibit, and the places in the reading of what it answers."""

    exhibit: Exhibit
    answers: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Match:
    answering: tuple[Answering, ...]
    # The ids of the exhibits that answer most of what the offer requires.
    leads: tuple[str, ...]


def match(requirements: Sequence[Requirement], exhibits: Exhibits) -> Match:
    answers: dict[Exhibit, list[int]] = {}
    for place, requirement in enumerate(requirements):
        shown = (exhibits.showing(source) for source in requirement.evidence)
        for exhibit in dict.fromkeys(filter(None, shown)):
            answers.setdefault(exhibit, []).append(place)
    in_order = sorted(answers, key=exhibits.order)
    answering = tuple(Answering(e, tuple(answers[e])) for e in in_order)
    return Match(answering, _leads(answering, requirements))


def _leads(
    answering: Iterable[Answering], requirements: Sequence[Requirement]
) -> tuple[str, ...]:
    """The newest wins a tie: the list comes in that order."""

    def carries(one: Answering) -> float:
        return sum(_value(requirements[place]) for place in one.answers)

    strong = [one for one in answering if len(one.answers) > 1]
    best = sorted(strong, key=carries, reverse=True)[:_MOST_LEADS]
    return tuple(one.exhibit.id for one in best)


def _value(requirement: Requirement) -> float:
    return _WEIGHT[requirement.need] * _WORTH[requirement.coverage]


def closeness(requirements: Sequence[Requirement]) -> float:
    """From 0 to 1: a point in part counts half, a required one double."""
    most = sum(_WEIGHT[requirement.need] for requirement in requirements)
    return sum(map(_value, requirements)) / most if most else 0.0


def figure(requirements: Sequence[Requirement], catalogue: Catalogue) -> int | None:
    """How much of what is asked the CV data shows, of 100.

    None before a reading, and when the reading is out of date.
    """
    if not requirements or is_out_of_date(requirements, catalogue):
        return None
    return round(100 * closeness(requirements))


def figure_with(
    requirements: Sequence[Requirement], quotes: Collection[str], catalogue: Catalogue
) -> int | None:
    """The same figure, had the CV data shown all of what *quotes* ask."""
    shown = {"coverage": Coverage.YES}
    closed = [
        r.model_copy(update=shown) if r.quote in quotes else r for r in requirements
    ]
    return figure(closed, catalogue)


def worth_closing(requirement: Requirement) -> float:
    """What the match lacks for want of this one point."""
    return _WEIGHT[requirement.need] * _WORTH[Coverage.YES] - _value(requirement)


def is_out_of_date(requirements: Iterable[Requirement], catalogue: Catalogue) -> bool:
    """Whether a point rests only on words that left the CV data since."""
    return any(
        r.evidence and all(catalogue.saying(source) is None for source in r.evidence)
        for r in requirements
    )


def in_order(requirements: Iterable[Requirement]) -> tuple[Requirement, ...]:
    """What is required first, otherwise as the reading has it."""
    return tuple(sorted(requirements, key=lambda r: r.need is Need.PLUS))


def misreadings(
    text: str, requirements: Sequence[Requirement], catalogue: Catalogue
) -> Iterator[str]:
    """What in a reading is not in the offer, or not in the CV data."""
    quotes = [requirement.quote for requirement in requirements]
    for requirement in requirements:
        if not is_quoted(requirement.quote, text):
            yield f'the offer does not say "{requirement.quote}"'
        if quotes.count(requirement.quote) > 1:
            yield f'"{requirement.quote}" is listed twice'
        for source in requirement.evidence:
            if catalogue.saying(source) is None:
                yield f'the CV data has no statement or fact "{source}"'
