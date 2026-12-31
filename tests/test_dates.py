"""How each format words a range of dates."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from cv_forge.render.dates import (
    conference_period,
    html_period,
    markdown_period,
    source_period,
)


def dated(start: str, end: str) -> SimpleNamespace:
    return SimpleNamespace(start_date=start, end_date=end)


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        ("2021", "2023", "2021–2023"),
        ("2022-06", "2022-12", "Jun–Dec 2022"),
        ("2021-11", "2022-02", "Nov 2021–Feb 2022"),
        ("2022-06", "2023", "Jun 2022–2023"),
        ("1999", "1999", "1999"),
        ("2022-06", "2022-06", "Jun 2022"),
        ("2025", "", "2025–Present"),
        ("2025-03", "", "Mar 2025–Present"),
        ("", "", ""),
    ],
)
def test_page_words_a_period_for_readers(start, end, expected):
    assert html_period(dated(start, end)) == expected


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        ("2020", "2023", "2020--2023"),
        ("2022", "2022", "2022"),
        ("2022-06", "2022-12", "Jun--Dec 2022"),
        ("2021-03", "2023-09", "Mar 2021--Sep 2023"),
        ("2021-06", "2023", "Jun 2021--2023"),
        ("2020", "", "2020--Now"),
        ("", "2023", ""),
    ],
)
def test_latex_and_typst_write_a_period_with_a_double_hyphen(start, end, expected):
    assert source_period(dated(start, end)) == expected


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        ("2020", "2023", "2020–2023"),
        ("2022-06", "2022-12", "2022-06–2022-12"),
        ("2020", "", "2020–Present"),
        ("", "2023", ""),
    ],
)
def test_markdown_keeps_the_dates_as_the_data_writes_them(start, end, expected):
    assert markdown_period(dated(start, end)) == expected


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        ("2026-03-03", "2026-03-04", "Mar 3–4, 2026"),
        ("2019-07-28", "2019-08-02", "Jul 28–Aug 2, 2019"),
        ("2025-12-30", "2026-01-02", "Dec 30, 2025–Jan 2, 2026"),
        ("2025-08-02", "2025-08-02", "Aug 2, 2025"),
        ("2025-08-02", "", "Aug 2, 2025"),
        ("2008", "2008", "2008"),
        ("", "", ""),
    ],
)
def test_conference_says_its_days_once(start, end, expected):
    assert conference_period(dated(start, end)) == expected


def test_conference_period_takes_the_dash_of_its_format():
    days = dated("2026-03-03", "2026-03-04")
    assert conference_period(days, dash="--") == "Mar 3--4, 2026"
