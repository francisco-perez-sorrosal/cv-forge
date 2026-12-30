"""Every offer at its step, whichever of the two places keeps it."""

from __future__ import annotations

import asyncio

import pytest

from cv_forge.control.finder.find import Standing
from cv_forge.control.pipeline import pipeline_view
from tests.support.finding import ONE, READING, TWO, look, read, reads
from tests.support.job_boards import ashby, ashby_job

pytestmark = pytest.mark.anyio


@pytest.fixture
def scripts(center) -> list:
    return center.finder.reader._agent.scripts


@pytest.fixture
def see(center):
    return lambda: pipeline_view(center.board, center.turns, center.finder)


@pytest.fixture
def steps(see):
    """The ids at every step that has any."""
    return lambda: {
        str(step): [card["id"] for card in cards]
        for step, cards in see()["steps"].items()
        if cards
    }


@pytest.fixture
async def matched(finder, scripts):
    scripts.append(reads())
    await look(finder)
    await read(finder, ONE)
    return finder


class TestTheSteps:
    async def test_an_offer_nobody_chose_is_only_counted(self, finder, see, steps):
        await look(finder)
        assert steps() == {}
        shelf = see()["shelf"]
        assert (shelf["in_a_week"], shelf["in_a_month"]) == (0, 2)

    async def test_a_saved_one_waits_before_the_match(self, finder, steps):
        await look(finder)
        finder.put(ONE, Standing.KEPT)
        assert steps() == {"find": [ONE]}

    async def test_one_is_at_its_match_from_the_moment_it_is_read(
        self, finder, scripts, see, steps
    ):
        async def for_ever(order, hear):
            await asyncio.Event().wait()

        scripts.append(for_ever)
        await look(finder)
        finder.reader.read([ONE])
        assert steps() == {"match": [ONE]}
        assert see()["reading"] == 1

    async def test_the_closest_match_comes_first(self, matched, scripts, steps):
        covered = [r | {"coverage": "yes", "missing": ""} for r in READING[:1]]
        scripts.append(reads(requirements=covered))
        await read(matched, TWO)
        assert steps() == {"match": [TWO, ONE]}

    async def test_from_a_cv_to_an_application(self, center, matched, steps):
        desk = matched.take(ONE)
        assert steps() == {"tailor": [desk]}
        await center.board.approve(desk, 1)
        assert steps() == {"send": [desk]}
        center.board.mark_applied(desk, applied=True)
        assert steps() == {"applied": [desk]}


class TestTheCard:
    async def test_a_cv_remembers_where_its_offer_was(self, matched, boards, see):
        matched.take(ONE)
        boards.answers["acme"] = ashby(ashby_job("two"))
        await look(matched)
        (card,) = see()["steps"]["tailor"]
        assert (card["origin"], card["posted_on"]) == ("Company board", "2026-12-01")
        assert card["is_gone"]
        assert card["figure"] == 33

    async def test_one_from_before_the_finder_has_its_link(self, desk, see):
        (card,) = see()["steps"]["tailor"]
        assert (card["id"], card["origin"]) == (desk, "acme.example")
        assert card["posted_on"] is None


class TestPutAway:
    async def test_what_got_further_than_the_list_can_come_back(
        self, center, matched, desk, see, steps
    ):
        matched.put(ONE, Standing.DISMISSED)
        matched.put(TWO, Standing.DISMISSED)
        center.board.archive(desk, archived=True)
        assert [card["id"] for card in see()["away"]] == [desk, ONE]
        assert steps() == {}
