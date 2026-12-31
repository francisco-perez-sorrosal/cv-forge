"""The career as a line: its scale, its milestones, and where each entry sits.

Pure functions over the loaded data. The only "now" they know is the release
tag, an input: the same data and tag always draw the same line.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from operator import itemgetter

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import Education, Project, Resume, WorkEntry
from cv_forge.render.dates import EN_DASH, PRESENT, Dated

# A calendar-versioned release tag: 2026.09.14, or 2026.09.14.2 for a later
# release on the same day.
_CALENDAR_TAG = re.compile(r"(\d{4})\.(\d{2})\.(\d{2})(?:\.\d+)?")
# A date as the data writes it: a year, with a month and a day when known.
# Anything else is not a date, whatever digits it starts with.
_DATE = re.compile(r"(\d{4})(?:-(\d{2}))?(?:-\d{2})?")
_MONTHS_IN_YEAR = 12


def release_day(release_tag: str | None) -> date | None:
    """Day a calendar-versioned release tag names; None for any other tag."""
    match = _CALENDAR_TAG.fullmatch(release_tag or "")
    if not match:
        return None
    try:
        return date(int(match[1]), int(match[2]), int(match[3]))
    except ValueError:
        return None


# --- Moments ---


def moment(date_str: str, *, closing: bool = False) -> float | None:
    """A written date as a fractional year, or None when it is not a date.

    A start falls at the opening of its year or month and an end at the
    close, so '2022' to '2022' spans a whole year: 2022.0 to 2023.0.
    """
    match = _DATE.fullmatch(date_str or "")
    if not match:
        return None
    year, month = int(match[1]), match[2]
    if month is None:
        return float(year + 1 if closing else year)
    months = int(month) if closing else int(month) - 1
    return year + months / _MONTHS_IN_YEAR


def year_of(date_str: str) -> int | None:
    """The year a written date falls in, or None when it is not a date."""
    match = _DATE.fullmatch(date_str or "")
    return int(match[1]) if match else None


def years_span(entries: Iterable[Dated]) -> str:
    """First start to last end of dated *entries*, in years.

    '2012–2024', '1999–Present' while any end is open, '2004' within one
    year, '' when nothing is dated.
    """
    dated = [
        (year, entry.end_date)
        for entry in entries
        if (year := year_of(entry.start_date)) is not None
    ]
    if not dated:
        return ""
    start = min(year for year, _ in dated)
    if not all(end for _, end in dated):
        return f"{start}{EN_DASH}{PRESENT}"
    ends = (year_of(end) for _, end in dated)
    end = max((year for year in ends if year is not None), default=start)
    return str(start) if start == end else f"{start}{EN_DASH}{end}"


def by_start(
    roles: Iterable[WorkEntry], *, latest_first: bool = False
) -> list[tuple[float, WorkEntry]]:
    """Each dated role with the moment it started; the data's order breaks a tie."""
    dated = [
        (started, role)
        for role in roles
        if (started := moment(role.start_date)) is not None
    ]
    return sorted(dated, key=itemgetter(0), reverse=latest_first)


def latest_role(roles: Iterable[WorkEntry]) -> WorkEntry | None:
    """The role that started last."""
    return next((role for _, role in by_start(roles, latest_first=True)), None)


# --- Scale ---


@dataclass(frozen=True)
class CareerScale:
    """The stretch of time the page draws: first role to the latest year known."""

    start: float
    end: float

    def position(self, at: float) -> float:
        """Where a moment falls on the scale, from 0 at its start to 1 at its end."""
        share = (at - self.start) / (self.end - self.start)
        return min(1.0, max(0.0, share))

    def span_style(self, entry: Dated) -> str:
        """An entry's place on the scale as custom properties, '' when undated.

        '--from:0.2500;--to:0.5000' reads as: starts a quarter of the way
        along and ends halfway. An open end runs to the end of the scale, and
        '--cut-start:1' marks an entry that began before the scale does.
        """
        start = moment(entry.start_date)
        if start is None:
            return ""
        end = moment(entry.end_date, closing=True)
        begins, stops = self.position(start), self.position(end or self.end)
        style = f"--from:{begins:.4f};--to:{stops:.4f}"
        # The scale starts at the first role: what began earlier (a first
        # degree) is cut at its start, and says so for whoever draws it.
        return style + ";--cut-start:1" if start < self.start else style


def career_scale(resume: Resume, release_tag: str | None) -> CareerScale | None:
    """The scale from the first role to the end of the latest year known.

    That year is the release's when the tag is dated and it is later than
    anything the data records, and the data's own latest year otherwise.
    """
    roles = by_start(resume.work)
    if not roles:
        return None
    years = _recorded_years(resume)
    if released := release_day(release_tag):
        years.append(released.year)
    start, _ = roles[0]
    return CareerScale(start=start, end=float(max(years) + 1))


def _recorded_years(resume: Resume) -> list[int]:
    """Every year a dated entry of the data falls in."""
    spanned: list[Dated] = [*resume.work, *resume.education, *resume.conferences]
    spanned += [project for work in resume.work for project in work.projects]
    written = [d for entry in spanned for d in (entry.start_date, entry.end_date)]
    written += [publication.release_date for publication in resume.publications]
    written += [certificate.date for certificate in resume.certificates]
    written += [patent.date for patent in resume.patents]
    return [year for year in map(year_of, written) if year is not None]


def span_styles(resume: Resume, scale: CareerScale | None) -> dict[str, str]:
    """Entry id -> its place on the scale, for every dated role, project and degree."""
    if scale is None:
        return {}
    entries: list[WorkEntry | Education | Project] = [*resume.work, *resume.education]
    entries += [project for work in resume.work for project in work.projects]
    styles = {entry.id: scale.span_style(entry) for entry in entries}
    return {entry_id: style for entry_id, style in styles.items() if style}


# --- Milestones ---


@dataclass(frozen=True)
class Milestone:
    """A dated point on the career line, linked to the entry it marks."""

    year: str
    label: str
    entry_id: str
    # Custom property that places the point on the scale: '--at:0.4815'.
    style: str


def milestones(store: ResumeStore, scale: CareerScale | None) -> tuple[Milestone, ...]:
    """The career line: the year each employer first appears, earliest first.

    One point per employer, at the start of the first role held there, so the
    line shows every move and no promotion.
    """
    if scale is None:
        return ()
    first_at: dict[str, tuple[float, WorkEntry]] = {}
    for started, role in by_start(store.resume.work):
        first_at.setdefault(role.institution_id, (started, role))
    return tuple(
        Milestone(
            year=str(year_of(role.start_date)),
            label=store.resume.institution_name(employer),
            entry_id=role.id,
            style=f"--at:{scale.position(started):.4f}",
        )
        for employer, (started, role) in first_at.items()
    )
