"""A match as the page draws it: what is asked, the work that shows it, the links."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import Any

from cv_forge.control.catalogue import Catalogue
from cv_forge.control.exhibits import Exhibits
from cv_forge.control.match import Match, figure, is_out_of_date, match
from cv_forge.control.offer import Coverage, Requirement

# What the page is sent.
type Json = dict[str, Any]


def works_view(requirements: Sequence[Requirement], exhibits: Exhibits) -> list[Json]:
    """The work that answers something, with the places of what it answers."""
    found: Match = match(requirements, exhibits)
    return [
        {
            "id": one.exhibit.id,
            "name": one.exhibit.name,
            "place": one.exhibit.place,
            "years": one.exhibit.years,
            "capabilities": one.exhibit.capabilities,
            "answers": one.answers,
            "leads": one.exhibit.id in found.leads,
        }
        for one in found.answering
    ]


def ask_view(
    requirement: Requirement, catalogue: Catalogue, exhibits: Exhibits
) -> Json:
    return {
        "area": requirement.area,
        "quote": requirement.quote,
        "need": requirement.need,
        "coverage": requirement.coverage,
        "missing": requirement.missing,
        "evidence": [source_view(i, catalogue, exhibits) for i in requirement.evidence],
    }


def source_view(source: str, catalogue: Catalogue, exhibits: Exhibits) -> Json:
    statement = catalogue.statements.get(source)
    exhibit = exhibits.showing(source)
    return {
        "id": source,
        "text": catalogue.saying(source) or "Not in your CV data any more.",
        "entry": statement.entry if statement else "",
        "work": exhibit and exhibit.id,
        "can_be_picked": statement is not None,
    }


def marks_view(requirements: Sequence[Requirement], catalogue: Catalogue) -> Json:
    """A reading at a glance: a mark for each point, and what is not covered."""
    counts = Counter(requirement.coverage for requirement in requirements)
    return {
        "figure": figure(requirements, catalogue),
        "is_out_of_date": is_out_of_date(requirements, catalogue),
        "marks": [{"need": r.need, "coverage": r.coverage} for r in requirements],
        "counts": {coverage.value: counts[coverage] for coverage in Coverage},
        "gaps": [r.area for r in requirements if r.coverage is Coverage.NO],
    }
