"""Text the HTML page words itself: periods, counts, labels and marked figures.

Pure functions from data to text. Each returns plain text and leaves escaping
to the template, except `mark_figures`, which escapes what it is given.
"""

from __future__ import annotations

import re

from markupsafe import Markup, escape

from cv_forge.models.resume import Project
from cv_forge.render.dates import MONTH_NAMES, parse_date

EN_DASH = "\u2013"
PRESENT = "Present"
_SENTENCE_ENDINGS = (".", "!", "?")
# What a role's panel can hold: the word a reader sees, the project field behind it.
_PANEL_CONTENTS = (
    ("goals", "goal"),
    ("descriptions", "description"),
    ("stack", "keywords"),
)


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


def project_label(project: Project, outcomes_inside: int) -> str:
    """Label a project's own panel by what it holds, or '' when it holds nothing.

    'goal, description, 2 outcomes, notes, stack' names only what the project
    fills in, and counts the outcomes its role does not already show. The
    description goes by the label the data gives it ('method'), as its panel
    prints it.
    """
    contents = (
        ("goal", project.goal),
        ((project.description_label or "description").lower(), project.description),
        (counted(outcomes_inside, "outcome"), outcomes_inside),
        ("notes", project.highlights),
        ("stack", project.keywords),
    )
    return ", ".join(word for word, held in contents if held)


# --- Figures inside outcomes ---

# A number with its sign, range and unit: '22.23%', '+10%', '≈ 30', '3.1-5.9%',
# '20,000', '2×', with the word before it when there is one.
_FIGURE = re.compile(
    r"""
    (?:(?P<word_before>[^\W\d_]+)\s+)?          # the word the number follows
    (?<![\w.,/#&=-])                            # not the tail of a word or code
    (?P<figure>
        (?P<prefix>[≈~+\u2212<>]\s?)?
        \d+(?:,\d{3})*(?:\.\d+)?
        (?:[-\u2013]\d+(?:\.\d+)?)?             # a range: 3.1-5.9
        (?P<unit>%|[x×](?![\w]))?
    )
    (?![\w(]|[.,]\d)                            # not the head of a word or number
    """,
    re.VERBOSE,
)
_YEAR = re.compile(r"(?:19|20)\d{2}")


def mark_figures(text: str) -> Markup:
    """Escape *text* and wrap each figure it states in `<span class="figure">`.

    A figure is a number a reader would quote: a percentage, a count, a ratio,
    a range. Left alone, because they name things instead of measuring them:
    years ('ACL 2019'), a bare number after a capitalised word ('Llama 2') or
    in brackets ('alert(1)'), and digits inside a word ('T5', 'k8s').

    The text is cut into pieces first and every piece is escaped on its own,
    so whatever the text holds reaches the page as text.
    """
    pieces: list[Markup] = []
    position = 0
    for match in _FIGURE.finditer(text):
        if not _is_figure(match, text):
            continue
        start, end = match.span("figure")
        pieces.append(escape(text[position:start]))
        pieces.append(Markup('<span class="figure">{}</span>').format(match["figure"]))
        position = end
    pieces.append(escape(text[position:]))
    return Markup("").join(pieces)


def _is_figure(match: re.Match[str], text: str) -> bool:
    """Whether a matched number measures something, by the rules `mark_figures` states."""
    measured = bool(match["prefix"] or match["unit"])
    start = match.start("figure")
    opens_text = start == 0
    after_space = opens_text or text[start - 1].isspace()
    after_bracket = not opens_text and text[start - 1] == "("
    if measured:
        return after_space or after_bracket
    if not after_space or _YEAR.fullmatch(match["figure"]):
        return False
    word_before = match["word_before"] or ""
    return not word_before[:1].isupper()
