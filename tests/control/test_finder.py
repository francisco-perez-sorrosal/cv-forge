"""The shelf of offers found: what fills it, what is read, what becomes of one."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest

from cv_forge.control.agent.port import Ending
from cv_forge.control.agent.prompt import READ_THE_OFFER
from cv_forge.control.board import Refused
from cv_forge.control.conversation import Halt, ReadTheOffer
from cv_forge.control.finder.criteria import Criteria
from cv_forge.control.finder.find import Search, Standing
from cv_forge.control.finder.finder import Finder
from cv_forge.control.finder.view import Wanted, find_view, finds_view, search_view
from cv_forge.control.launch import assemble
from cv_forge.control.offer import MOST_REQUIREMENTS, Coverage
from cv_forge.control.web.app import ControlCenter
from tests.support.control_center import (
    PYTHON,
    RecordingPublisher,
    ScriptedAgent,
    catalogue,
)
from tests.support.finding import ACME, BOLT, ONE, READING, TWO, look, read, reads
from tests.support.job_boards import ashby, ashby_job, lever, lever_job

pytestmark = pytest.mark.anyio


def ends(halt: Halt, detail: str = ""):
    async def script(order, hear):
        return Ending(None, halt, detail)

    return script


def scripts(center: ControlCenter) -> list:
    return center.finder.reader._agent.scripts


def ids(finder: Finder) -> set[str]:
    return {find.posting.id for find in finder.shelf.finds()}


class TestLooking:
    async def test_brings_what_fits(self, finder, boards):
        boards.answers["acme"] = ashby(ashby_job(), ashby_job("x", title="Recruiter"))
        await look(finder)
        assert ids(finder) == {ONE}
        assert finder.lookout.progress is None

    async def test_a_board_that_fails_is_named_and_stops_nobody(self, finder):
        finder.shelf.change_search(Search(sources=(BOLT, ACME)))
        await look(finder)
        assert ids(finder) == {ONE, TWO}
        assert list(finder.shelf.looked.troubles) == ["lever:bolt"]
        bolt = search_view(finder)["boards"][1]
        assert (bolt["company"], bolt["trouble"][:6]) == ("Bolt", "it has")

    async def test_an_offer_nobody_worked_on_goes_with_its_board(self, finder, boards):
        await look(finder)
        finder.shelf.put(TWO, Standing.KEPT)
        boards.answers["acme"] = ashby()
        await look(finder)
        assert ids(finder) == {TWO}
        assert finder.shelf.find(TWO).gone_at is not None

    async def test_a_board_that_fails_takes_nothing_away(self, finder, boards):
        await look(finder)
        boards.answers["acme"] = "it did not answer in time"
        await look(finder)
        assert ids(finder) == {ONE, TWO}

    async def test_what_was_dismissed_does_not_come_back(self, finder):
        await look(finder)
        finder.shelf.put(ONE, Standing.DISMISSED)
        await look(finder)
        assert finder.shelf.find(ONE).standing is Standing.DISMISSED

    async def test_a_reading_holds_while_the_offer_says_what_it_quotes(
        self, center, finder, boards
    ):
        scripts(center).append(reads())
        await look(finder)
        await read(finder, ONE)
        text = "New! You know Python. Cobol a plus."
        boards.answers["acme"] = ashby(ashby_job(descriptionPlain=text))
        await look(finder)
        assert finder.shelf.find(ONE).is_read
        boards.answers["acme"] = ashby(ashby_job(descriptionPlain="You know Rust."))
        await look(finder)
        assert not finder.shelf.find(ONE).is_read
        assert finder.shelf.find(ONE).is_reworded

    async def test_it_all_outlives_a_restart(self, tmp_path, center, finder, boards):
        await look(finder)
        finder.shelf.put(ONE, Standing.KEPT)
        again = assemble(
            tmp_path, catalogue(), ScriptedAgent(), RecordingPublisher(), boards
        ).finder
        assert again.shelf.find(ONE) == finder.shelf.find(ONE)
        assert again.shelf.search.sources == (ACME,)
        assert again.shelf.looked == finder.shelf.looked

    async def test_the_first_look_waits_for_the_person(self, finder):
        assert not finder.lookout.is_due

    async def test_the_next_is_due_a_day_later(self, finder):
        await look(finder)
        assert not finder.lookout.is_due
        tomorrow = finder.shelf.looked.at + timedelta(days=1)
        finder.lookout._now = lambda: tomorrow
        assert finder.lookout.is_due


class TestReadingAgain:
    async def test_of_many_only_the_first_are_read(self, finder, boards, monkeypatch):
        monkeypatch.setattr("cv_forge.control.finder.finder.MOST_AT_A_TIME", 1)
        await look(finder)
        finder.read_again([ONE, TWO])
        assert finder.reader.is_reading(ONE)
        assert not finder.reader.is_reading(TWO)


class TestALookThatWentWrong:
    async def test_without_a_network_the_next_look_stays_due(self, finder, boards):
        await look(finder)
        before = finder.shelf.looked.at
        boards.answers.clear()
        await look(finder, no_older_than=timedelta(0))
        assert finder.shelf.looked.troubles
        assert finder.shelf.looked.at == before

    async def test_old_answers_do_not_pass_for_a_new_look(self, finder):
        await look(finder)
        before = finder.shelf.looked.at
        await finder.change_search(finder.shelf.search)
        await finder.lookout._looking
        assert finder.shelf.looked.at == before

    async def test_a_look_that_replaces_another_is_as_strict(self, finder, boards):
        await look(finder)
        finder.lookout.look(no_older_than=timedelta(0))
        await look(finder, no_older_than=timedelta(days=1))
        assert boards.asked == ["acme", "acme"]


class TestWhatToLookFor:
    async def test_narrowing_applies_at_once_and_spares_what_was_worked_on(
        self, finder
    ):
        await look(finder)
        finder.shelf.put(TWO, Standing.KEPT)
        criteria = Criteria(titles=("researcher",))
        finder.shelf.change_search(Search(criteria=criteria, sources=(ACME,)))
        assert ids(finder) == {TWO}

    async def test_widening_does_not_ask_the_board_again(self, finder, boards):
        await look(finder)
        boards.asked.clear()
        narrow = Criteria(titles=("researcher",))
        await finder.change_search(Search(criteria=narrow, sources=(ACME,)))
        await finder.change_search(Search(sources=(ACME,)))
        await finder.lookout._looking
        assert ids(finder) == {ONE, TWO}
        assert boards.asked == []

    async def test_a_company_is_added_only_if_it_has_a_board(self, finder, boards):
        with pytest.raises(Refused, match="Bolt: it has no board"):
            await finder.add_board(BOLT)
        boards.answers["bolt"] = lever(lever_job())
        await finder.add_board(BOLT)
        assert finder.shelf.search.sources == (ACME, BOLT)
        with pytest.raises(Refused, match="on the list already"):
            await finder.add_board(BOLT)

    async def test_a_company_removed_takes_its_offers_along(self, finder):
        await look(finder)
        await finder.remove_board(ACME.id)
        assert ids(finder) == set()


class TestTheOrder:
    async def test_offers_that_share_words_with_the_cv_come_first(self, finder, boards):
        boards.answers["acme"] = ashby(
            ashby_job("one", descriptionPlain="We bake bread."),
            ashby_job("two", descriptionPlain="Python, Python and Python for agents."),
        )
        await look(finder)
        found = finds_view(finder, Wanted())["found"]
        assert [row["id"] for row in found] == [TWO, ONE]
        assert "agent" in found[0]["terms"]

    async def test_or_the_newest(self, finder, boards):
        boards.answers["acme"] = ashby(
            ashby_job("one"),
            ashby_job("two", publishedAt="2026-12-05T00:00:00+00:00"),
        )
        await look(finder)
        found = finds_view(finder, Wanted(order="newest"))["found"]
        assert [row["id"] for row in found] == [TWO, ONE]

    async def test_a_few_words_leave_only_the_offers_they_name(self, finder, boards):
        boards.answers["acme"] = ashby(ashby_job(), ashby_job("two", title="Architect"))
        await look(finder)
        found = finds_view(finder, Wanted(words="acme ARCH"))
        assert [row["id"] for row in found["found"]] == [TWO]
        assert found["found_in_all"] == 1


class TestReading:
    async def test_shows_what_is_asked_and_the_work_that_answers_it(
        self, center, finder
    ):
        scripts(center).append(reads())
        await look(finder)
        await read(finder, ONE)
        view = find_view(finder, ONE)
        assert view["counts"] == {"yes": 0, "partly": 1, "no": 1}
        assert [work["id"] for work in view["works"]] == ["work-b"]
        assert view["works"][0]["answers"] == (0,)

    async def test_the_agent_has_one_tool_and_the_offer_as_data(self, center, finder):
        scripts(center).append(reads())
        await look(finder)
        await read(finder, ONE)
        (order,) = finder.reader._agent.orders
        assert [tool.name for tool in order.tools] == ["read_offer"]
        assert order.session is None
        assert order.message.startswith("<offer-")

    async def test_words_the_offer_does_not_have_are_refused(self, center, finder):
        replies = []

        async def invents(order, hear):
            (tool,) = order.tools
            wrong = [READING[0] | {"quote": "know Rust"}]
            read = tool.arguments.model_validate({"requirements": wrong})
            replies.append(await tool.run(read))
            return Ending("s")

        scripts(center).append(invents)
        await look(finder)
        await read(finder, ONE)
        assert replies[0].is_refusal
        assert not finder.shelf.find(ONE).is_read
        assert finder.reader.reading(ONE).trouble.why is Halt.FAILED

    async def test_a_limit_stops_the_readings_that_wait(self, center, finder):
        scripts(center).extend([ends(Halt.LIMIT, "2026-12-30T20:00:00Z")] * 2)
        await look(finder)
        finder.reader._places = asyncio.Semaphore(1)
        await read(finder, ONE, TWO)
        assert finder.reader.reading(ONE).trouble.why is Halt.LIMIT
        assert finder.reader.reading(TWO) is None
        assert len(finder.reader._agent.orders) == 1

    async def test_it_can_be_stopped(self, center, finder):
        async def for_ever(order, hear):
            await asyncio.Event().wait()

        scripts(center).append(for_ever)
        await look(finder)
        finder.reader.read([ONE])
        await asyncio.sleep(0)
        finder.reader.stop()
        assert finder.reader.under_way == 0
        assert finder.reader.reading(ONE) is None

    async def test_only_so_many_at_a_time(self, finder):
        with pytest.raises(Refused, match="10 at a time"):
            finder.reader.read(str(n) for n in range(11))

    async def test_an_offer_that_leaves_its_board_meanwhile_is_kept(
        self, center, finder, boards
    ):
        async def slowly(order, hear):
            boards.answers["acme"] = ashby(ashby_job("two"))
            await look(finder, no_older_than=timedelta(0))
            return await reads()(order, hear)

        await look(finder)
        scripts(center).append(slowly)
        await read(finder, ONE)
        assert finder.shelf.find(ONE).is_read
        assert finder.shelf.find(ONE).gone_at

    async def test_one_chosen_stays_though_it_left_and_was_not_read(
        self, center, finder, boards
    ):
        async def fails(order, hear):
            boards.answers["acme"] = ashby(ashby_job("two"))
            await look(finder)
            return Ending(None, Halt.FAILED, "")

        await look(finder)
        scripts(center).append(fails)
        await read(finder, ONE)
        assert finder.shelf.find(ONE).gone_at
        assert finder.reader.reading(ONE).trouble.why is Halt.FAILED

    async def test_none_is_chosen_when_one_of_them_cannot_be(self, center, finder):
        await look(finder)
        center.finder.turns.read_offer = lambda desk: None
        finder.take(TWO)
        with pytest.raises(Refused, match="writing a CV"):
            finder.reader.read([ONE, TWO])
        assert finder.shelf.find(ONE).standing is Standing.OPEN

    async def test_what_is_put_away_is_not_read_on(self, center, finder):
        async def for_ever(order, hear):
            await asyncio.Event().wait()

        scripts(center).append(for_ever)
        await look(finder)
        finder.reader.read([ONE])
        finder.put(ONE, Standing.DISMISSED)
        assert finder.reader.under_way == 0

    async def test_the_agent_is_told_what_it_may_record(self, finder):
        told = finder.reader._instructions
        assert f"6 to {MOST_REQUIREMENTS} points" in told


class TestPuttingAway:
    async def test_the_last_put_away_is_the_first_listed(self, finder, boards):
        names = [f"job-{n}" for n in range(35)]
        boards.answers["acme"] = ashby(*map(ashby_job, names))
        await look(finder)
        for name in reversed(names):
            finder.shelf.put(f"ashby:acme:{name}", Standing.DISMISSED)
        view = finds_view(finder, Wanted())
        assert view["dismissed"][0]["id"] == "ashby:acme:job-0"
        assert view["dismissed_in_all"] == 35

    async def test_an_offer_off_its_board_is_not_brought_back(self, finder, boards):
        await look(finder)
        finder.shelf.put(ONE, Standing.KEPT)
        boards.answers["acme"] = ashby(ashby_job("two"))
        await look(finder, no_older_than=timedelta(0))
        with pytest.raises(Refused, match="off its board"):
            finder.shelf.put(ONE, Standing.OPEN)

    async def test_one_that_was_read_stays_the_persons_own(self, center, finder):
        scripts(center).append(reads())
        await look(finder)
        await read(finder, ONE)
        with pytest.raises(Refused, match="one of yours"):
            finder.shelf.put(ONE, Standing.OPEN)


class TestTaking:
    async def test_a_reading_that_no_longer_holds_is_made_anew(self, center, finder):
        await look(finder)
        lost = PYTHON.model_copy(update={"evidence": ("work-b#reworded",)})
        finder.put(ONE, Standing.KEPT)
        finder.shelf._save(finder.shelf.find(ONE), requirements=(lost,))
        assert find_view(finder, ONE)["is_out_of_date"]
        asked = []
        center.finder.turns.read_offer = asked.append
        desk = finder.take(ONE)
        assert asked == [desk]
        assert center.board.desk(desk).requirements == ()

    async def test_a_read_offer_goes_to_a_desk_with_its_reading(self, center, finder):
        scripts(center).append(reads())
        await look(finder)
        await read(finder, ONE)
        desk = center.board.desk(finder.take(ONE))
        assert desk.offer.name == "Agent Engineer, Acme"
        assert [r.coverage for r in desk.requirements] == [Coverage.PARTLY, Coverage.NO]
        assert center.board.messages(desk.offer.id) == [ReadTheOffer()]
        assert center.turns.running(desk.offer.id) is None

    async def test_the_desk_names_the_place_the_person_looks_for(
        self, center, finder, boards
    ):
        job = ashby_job(
            location="New York", secondaryLocations=[{"location": "San Francisco"}]
        )
        boards.answers["acme"] = ashby(job)
        center.turns.read_offer = lambda desk: None
        await look(finder)
        desk = center.board.desk(finder.take(ONE))
        assert desk.offer.place == "San Francisco"

    async def test_an_unread_one_is_read_there(self, center, finder):
        scripts(center).append(ends(Halt.STOPPED))
        await look(finder)
        desk = finder.take(ONE)
        assert center.turns.running(desk) is not None
        await asyncio.gather(*center.turns._tasks)
        assert READ_THE_OFFER in center.finder.reader._agent.orders[0].message

    async def test_it_is_taken_once(self, center, finder):
        scripts(center).append(reads())
        await look(finder)
        await read(finder, ONE)
        assert finder.take(ONE) == finder.take(ONE)
        assert len(center.board.desks()) == 1
        with pytest.raises(Refused, match="writing a CV"):
            finder.shelf.put(ONE, Standing.DISMISSED)
