"""The part of the shelf a person sees: how old, whose, in which order."""

from __future__ import annotations

import pytest

from cv_forge.control.finder.find import Search, Standing
from cv_forge.control.finder.view import Wanted, Within, finds_view
from tests.support.finding import ACME, BOLT, ONE, TWO, look, read, reads
from tests.support.job_boards import ashby, ashby_job, lever, lever_job

pytestmark = pytest.mark.anyio


def posted(name: str, day: str) -> dict:
    return ashby_job(name, publishedAt=f"{day}T00:00:00+00:00")


def names(view: dict) -> set[str]:
    return {row["id"].rpartition(":")[2] for row in view["found"]}


@pytest.fixture
async def aged(finder, boards):
    """Offers of today, of a fortnight, a month and a year ago."""
    boards.answers["acme"] = ashby(
        posted("today", "2026-12-10"),
        posted("fortnight", "2026-11-26"),
        posted("month", "2026-11-09"),
        posted("year", "2025-12-10"),
        ashby_job("undated", publishedAt=None),
    )
    await look(finder)
    return finder


class TestHowOld:
    @pytest.mark.parametrize(
        ("within", "left"),
        [
            (Within.WEEK, {"today", "undated"}),
            (Within.FORTNIGHT, {"today", "undated", "fortnight"}),
            (Within.MONTH, {"today", "undated", "fortnight", "month"}),
            (Within.ANY, {"today", "undated", "fortnight", "month", "year"}),
        ],
    )
    async def test_only_so_old(self, aged, within, left):
        """One without a date counts from the day it was found."""
        assert names(finds_view(aged, Wanted(within=within))) == left

    async def test_a_month_unless_the_person_says_otherwise(self, aged):
        assert names(finds_view(aged, Wanted())) == names(
            finds_view(aged, Wanted(within=Within.MONTH))
        )

    async def test_each_choice_says_what_it_would_leave(self, aged):
        view = finds_view(aged, Wanted(within=Within.WEEK))
        assert view["within"] == {"week": 2, "fortnight": 3, "month": 4, "any": 5}


class TestWhose:
    @pytest.fixture
    async def two(self, finder, boards):
        boards.answers["bolt"] = lever(lever_job("three"))
        finder.shelf.change_search(Search(sources=(BOLT, ACME)))
        await look(finder)
        return finder

    async def test_only_of_one_company(self, two):
        view = finds_view(two, Wanted(source=BOLT.id, within=Within.ANY))
        assert names(view) == {"three"}
        assert view["within"]["any"] == 1

    async def test_every_board_is_listed_with_what_it_has(self, two):
        """As the other filter stands, but not as this one does."""
        view = finds_view(two, Wanted(source=BOLT.id, within=Within.ANY))
        assert [(s["company"], s["found"]) for s in view["sources"]] == [
            ("Acme", 2),
            ("Bolt", 1),
        ]


class TestWhatWasDecided:
    async def test_what_the_person_chose_is_not_to_go_through_again(self, finder):
        await look(finder)
        finder.put(ONE, Standing.KEPT)
        view = finds_view(finder, Wanted())
        assert (names(view), view["dismissed"]) == ({"two"}, [])

    async def test_one_that_was_read_is_put_away_elsewhere(self, center, finder):
        center.finder.reader._agent.scripts.append(reads())
        await look(finder)
        await read(finder, ONE)
        finder.put(ONE, Standing.DISMISSED)
        finder.put(TWO, Standing.DISMISSED)
        view = finds_view(finder, Wanted())
        assert [row["id"] for row in view["dismissed"]] == [TWO]
        assert view["dismissed_in_all"] == 1
