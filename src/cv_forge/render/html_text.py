"""Text the HTML page words itself: periods, counts and panel labels.

Pure functions from data to text. Each returns plain text and leaves escaping
to the template.
"""

from __future__ import annotations

from cv_forge.models.resume import Project
from cv_forge.render.dates import MONTH_NAMES, parse_date

EN_DASH = "\u2013"
PRESENT = "Present"
_SENTENCE_ENDINGS = (".", "!", "?")
# What a role's panel can hold: the word a reader sees, the project field behind it.
_PANEL_CONTENTS = (("goals", "goal"), ("methods", "description"), ("stack", "keywords"))


# --- Periods and counts ---


def html_period(obj) -> str:
    """Format a date range for readers of the page.

    'Jun–Dec 2022', 'Nov 2021–Feb 2022', '2021–2023', '1999' for a range
    within one year or month, '2025–Present' while the end is open.
    """
    start = getattr(obj, "start_date", "")
    end = getattr(obj, "end_date", "")
    if not start:
        return ""
    if not end:
        return f"{month_and_year(start)}{EN_DASH}{PRESENT}"
    if start == end:
        return month_and_year(start)
    start_year, start_month = parse_date(start)
    end_year, end_month = parse_date(end)
    if start_year == end_year and start_month and end_month:
        months = f"{MONTH_NAMES[start_month]}{EN_DASH}{MONTH_NAMES[end_month]}"
        return f"{months} {start_year}"
    return f"{month_and_year(start)}{EN_DASH}{month_and_year(end)}"


def month_and_year(date_str: str) -> str:
    """Spell 'YYYY-MM' as 'Mon YYYY'; a bare 'YYYY' stays as it is."""
    year, month = parse_date(date_str)
    return f"{MONTH_NAMES[month]} {year}" if month else year


def counted(count: int, noun: str) -> str:
    """'1 project', '4 projects': *noun* in the number *count* calls for."""
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def sentences(fragments: list[str]) -> str:
    """Join text fragments into prose, each ending in exactly one full stop.

    The data writes some fragments with their closing punctuation and some
    without; adding a stop only where none closes the fragment avoids 'done..'.
    """
    stripped = (fragment.strip() for fragment in fragments)
    return " ".join(
        fragment if fragment.endswith(_SENTENCE_ENDINGS) else f"{fragment}."
        for fragment in stripped
        if fragment
    )


# --- Labels of the panels a reader opens ---


def panel_label(projects: list[Project], outcomes_inside: int) -> str:
    """Label the panel that holds a role's projects: how many, and what they say.

    '4 projects: 2 more outcomes, goals, methods, stack' counts the outcomes
    the role does not show itself and names only what some project fills in.
    A closed panel is read, and printed, as its label alone, so the label
    neither keeps quiet about an outcome nor promises content the panel lacks.
    """
    count = counted(len(projects), "project")
    outcomes = [counted(outcomes_inside, "more outcome")] if outcomes_inside else []
    described = [
        word
        for word, field in _PANEL_CONTENTS
        if any(getattr(project, field) for project in projects)
    ]
    contents = outcomes + described
    return f"{count}: {', '.join(contents)}" if contents else count
