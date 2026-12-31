"""How the CV data writes dates, and how each format words a range of them.

A date is 'YYYY', 'YYYY-MM' or, for a conference, 'YYYY-MM-DD'. A range without
an end is still open.
"""

from __future__ import annotations

from typing import Protocol

EN_DASH = "\u2013"
# What LaTeX and Typst typeset as an en dash.
SOURCE_DASH = "--"
PRESENT = "Present"
MONTH_NAMES = {
    "01": "Jan",
    "02": "Feb",
    "03": "Mar",
    "04": "Apr",
    "05": "May",
    "06": "Jun",
    "07": "Jul",
    "08": "Aug",
    "09": "Sep",
    "10": "Oct",
    "11": "Nov",
    "12": "Dec",
}


class Dated(Protocol):
    @property
    def start_date(self) -> str: ...
    @property
    def end_date(self) -> str: ...


def parse_date(date: str) -> tuple[str, str]:
    """The year and the month of *date*, the month '' when it names none."""
    year, month, _ = _parts(date)
    return year, month


def month_and_year(date: str) -> str:
    """Spell 'YYYY-MM' as 'Mon YYYY'; a bare 'YYYY' stays as it is."""
    year, month = parse_date(date)
    return f"{MONTH_NAMES[month]} {year}" if month else year


def markdown_period(entry: Dated) -> str:
    """The dates as the data writes them: '2022-06–2022-12', '2025–Present'."""
    if not entry.start_date:
        return ""
    return f"{entry.start_date}{EN_DASH}{entry.end_date or PRESENT}"


def html_period(entry: Dated) -> str:
    """Format a date range for readers of the page.

    'Jun–Dec 2022', 'Nov 2021–Feb 2022', '2021–2023', '1999' for a range
    within one year or month, '2025–Present' while the end is open.
    """
    start, end = entry.start_date, entry.end_date
    if not start:
        return ""
    if not end:
        return f"{month_and_year(start)}{EN_DASH}{PRESENT}"
    if start == end:
        return month_and_year(start)
    return _months_and_years(start, end, EN_DASH)


def source_period(entry: Dated) -> str:
    """Format a date range for the LaTeX and Typst sources.

    'Jun--Dec 2022', 'Mar 2021--Sep 2023', '2021--2023', '1999' for a range
    within one year, '2025--Now' while the end is open.
    """
    start, end = entry.start_date, entry.end_date
    if not start:
        return ""
    if not end:
        return f"{start}{SOURCE_DASH}Now"
    if start == end and not parse_date(start)[1]:
        return start
    return _months_and_years(start, end, SOURCE_DASH)


def conference_period(conference: Dated, *, dash: str = EN_DASH) -> str:
    """Format the days of a conference.

    'Mar 3–4, 2026', 'Jul 28–Aug 2, 2019', 'Dec 30, 2025–Jan 2, 2026',
    'Aug 2, 2025' for one day and '2008' when only the year is known.
    """
    start, end = conference.start_date, conference.end_date
    year, month, day = _parts(start)
    if not month:
        return year
    if not end or end == start:
        return _whole_day(start)
    end_year, end_month, end_day = _parts(end)
    if end_year != year:
        return f"{_whole_day(start)}{dash}{_whole_day(end)}"
    last = end_day if end_month == month else _day_of(end_month, end_day)
    return f"{_day_of(month, day)}{dash}{last}, {year}"


def _parts(date: str) -> tuple[str, str, str]:
    year, month, day = [*date.split("-"), "", ""][:3]
    return year, month, day.lstrip("0")


def _months_and_years(start: str, end: str, dash: str) -> str:
    """A range that is not open, its year said once when both ends share it."""
    start_year, start_month = parse_date(start)
    end_year, end_month = parse_date(end)
    if start_year == end_year and start_month and end_month:
        months = f"{MONTH_NAMES[start_month]}{dash}{MONTH_NAMES[end_month]}"
        return f"{months} {start_year}"
    return f"{month_and_year(start)}{dash}{month_and_year(end)}"


def _day_of(month: str, day: str) -> str:
    return f"{MONTH_NAMES[month]} {day}".rstrip()


def _whole_day(date: str) -> str:
    year, month, day = _parts(date)
    return f"{_day_of(month, day)}, {year}" if day else month_and_year(date)
