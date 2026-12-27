"""Tests for the rules that pick what the HTML page opens with.

The page writes nothing of its own: specialties, the quote's author, the
career scale and the key figures are each read off the data by a rule.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from cv_forge.models.resume import PatentStatus
from cv_forge.render.html_intro import (
    Quote,
    key_figures,
    lede,
    patents_noun,
    quote,
    specialties,
)
from cv_forge.render.html_timeline import CareerScale, career_scale, moment, years_span

EN_DASH = "\u2013"


class TestOpeningLines:
    @pytest.mark.parametrize(
        ("summary", "expected"),
        [
            pytest.param(
                "An engineer, specializing in agentic AI, machine learning, and "
                "distributed systems. More follows.",
                ("Agentic AI", "Machine learning", "Distributed systems"),
                id="a list of three",
            ),
            pytest.param(
                "Specialising in search and ranking; also hiring.",
                ("Search", "Ranking"),
                id="two, British spelling",
            ),
            pytest.param("I build widgets.", (), id="none named"),
        ],
    )
    def test_specialties_are_the_ones_the_summary_names(self, summary, expected):
        assert specialties(summary) == expected

    @pytest.mark.parametrize(
        ("summary", "expected"),
        [
            ("One. Two. Three.", "One. Two."),
            ("Only one.", "Only one."),
            ("No sentence end", "No sentence end"),
            ("", ""),
        ],
    )
    def test_lede_is_the_first_two_sentences(self, summary, expected):
        assert lede(summary) == expected

    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            pytest.param(
                '"Be the sculptor." -- S. Cajal',
                Quote('"Be the sculptor."', "S. Cajal"),
                id="with its author",
            ),
            pytest.param("Stay curious.", Quote("Stay curious.", ""), id="unsigned"),
            pytest.param(
                "A -- B -- C", Quote("A -- B", "C"), id="author after the last mark"
            ),
            pytest.param("", None, id="no quote"),
        ],
    )
    def test_quote_is_split_from_its_author(self, written, expected):
        assert quote(written) == expected


class TestCareerScale:
    @pytest.mark.parametrize(
        ("written", "closing", "expected"),
        [
            ("2022", False, 2022.0),
            ("2022", True, 2023.0),
            ("2022-06", False, 2022 + 5 / 12),
            ("2022-12", True, 2023.0),
            ("2026-10-06", False, 2026.75),
            ("", False, None),
            ("70001 not a date", False, None),
            ("20225", False, None),
        ],
    )
    def test_written_date_becomes_a_moment(self, written, closing, expected):
        assert moment(written, closing=closing) == expected

    @pytest.mark.parametrize(
        ("periods", "expected"),
        [
            ([("2012", "2015"), ("2023", "2024")], f"2012{EN_DASH}2024"),
            ([("2019", "2019")], "2019"),
            ([("1999", "2001"), ("2025", "")], f"1999{EN_DASH}Present"),
            ([("", "")], ""),
        ],
    )
    def test_span_runs_from_first_start_to_last_end(self, periods, expected):
        entries = [SimpleNamespace(start_date=s, end_date=e) for s, e in periods]
        assert years_span(entries) == expected

    @pytest.mark.parametrize(
        ("start", "end", "style"),
        [
            ("2000", "2004", "--from:0.0000;--to:0.5000"),
            ("2005-01", "2009-12", "--from:0.5000;--to:1.0000"),
            ("2008", "", "--from:0.8000;--to:1.0000"),
            ("", "", ""),
        ],
    )
    def test_entry_is_placed_between_its_start_and_its_end(self, start, end, style):
        scale = CareerScale(start=2000.0, end=2010.0)
        entry = SimpleNamespace(start_date=start, end_date=end)
        assert scale.span_style(entry) == style

    def test_scale_ends_with_the_release_year_when_it_is_the_latest(
        self, minimal_resume
    ):
        assert career_scale(minimal_resume, "2030.01.02").end == 2031.0

    def test_scale_ends_with_the_latest_year_the_data_records(self, minimal_resume):
        assert career_scale(minimal_resume, None) == CareerScale(2018.0, 2024.0)


class TestKeyFigureRules:
    @pytest.mark.parametrize(
        ("statuses", "noun"),
        [
            ([PatentStatus.application], "patent application"),
            ([PatentStatus.application] * 2, "patent applications"),
            ([PatentStatus.granted], "patent granted"),
            ([PatentStatus.granted] * 2, "patents granted"),
            ([PatentStatus.granted, PatentStatus.application], "patents"),
        ],
    )
    def test_patents_are_named_by_their_status(self, statuses, noun):
        patents = [SimpleNamespace(status=status) for status in statuses]
        assert patents_noun(SimpleNamespace(patents=patents)) == noun

    @pytest.mark.parametrize(
        ("release_tag", "years"),
        [
            pytest.param("2026.09.14", ["8"], id="dated release"),
            pytest.param("v1.0.12", [], id="undated release"),
            pytest.param(None, [], id="no release"),
            pytest.param("2018.03.01", [], id="release in the first year"),
        ],
    )
    def test_years_since_the_first_role_count_to_the_release(
        self, minimal_resume, release_tag, years
    ):
        figures = key_figures(minimal_resume, release_tag)
        assert [f.value for f in figures if "first role" in f.label] == years
