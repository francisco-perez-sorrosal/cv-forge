"""The gaps of all the matched offers: which are the same, and what is said of each."""

from __future__ import annotations

import asyncio

import pytest
from pydantic import ValidationError

from cv_forge.control.agent.port import Ending
from cv_forge.control.board import Refused
from cv_forge.control.conversation import Halt
from cv_forge.control.finder.find import Standing
from cv_forge.control.gaps.topic import Answer, Plan, Point, Topic, Topics
from cv_forge.control.gaps.view import gaps_view
from cv_forge.control.launch import assemble
from cv_forge.control.match import figure, figure_with
from cv_forge.control.offer import Coverage, Need, Requirement
from tests.support.control_center import (
    COBOL,
    PYTHON,
    RecordingPublisher,
    ScriptedAgent,
    StandInBoards,
    catalogue,
)
from tests.support.finding import ONE, TWO, look

pytestmark = pytest.mark.anyio
# The text of the stand-in offers says both.
LEARN, LEAVE = Answer(plan=Plan.LEARN), Answer(plan=Plan.LEAVE)
TOLD = Answer(plan=Plan.ADD, words="I kept a Cobol ledger at Beta in 2012.")
COBOL_POINTS = {
    Point(offer=ONE, quote=COBOL.quote),
    Point(offer=TWO, quote=COBOL.quote),
}


def called(requirement: Requirement, area: str, **changes) -> Requirement:
    return requirement.model_copy(update={"area": area, **changes})


def sorts(*topics: tuple[str, list[int]], refused: bool = False):
    """An agent that groups the numbered gaps this way."""

    async def script(order, hear):
        (tool,) = order.tools
        named = [{"name": name, "gaps": numbers} for name, numbers in topics]
        reply = await tool.run(tool.arguments.model_validate({"topics": named}))
        assert reply.is_refusal is refused, reply.text
        return Ending("s")

    return script


async def says_nothing(order, hear):
    return Ending(None, Halt.LIMIT, "")


@pytest.fixture
async def shelf(finder):
    await look(finder)
    return finder.shelf


@pytest.fixture
def ledger(center, shelf):
    return center.gaps


@pytest.fixture
def matched(shelf):
    """Have an offer read, as if an agent had answered so."""

    def match(offer: str, *asked: Requirement) -> None:
        shelf.put(offer, Standing.KEPT)
        shelf.record(offer, asked or (PYTHON, COBOL))

    return match


def topics_of(ledger) -> dict[str, int]:
    return {topic.name: len(topic.points) for topic in ledger.topics()}


class TestWhatCounts:
    async def test_what_is_lacking_or_shown_in_part(self, ledger, matched):
        covered = called(PYTHON, "Python", coverage=Coverage.YES)
        matched(ONE, covered, COBOL)
        matched(TWO)
        assert topics_of(ledger) == {"Cobol": 2, "Python": 1}

    async def test_an_offer_put_away_takes_its_gaps_along(self, ledger, matched, shelf):
        matched(ONE)
        shelf.put(ONE, Standing.DISMISSED)
        assert ledger.topics() == []
        shelf.put(ONE, Standing.KEPT)
        assert topics_of(ledger) == {"Python": 1, "Cobol": 1}

    async def test_an_offer_with_a_cv_counts_as_it_is_read_there(
        self, ledger, matched, center
    ):
        matched(ONE)
        desk = center.finder.take(ONE)
        assert topics_of(ledger) == {"Python": 1, "Cobol": 1}
        reading = (called(COBOL, "Mainframes"),)
        center.board.read_offer(desk, reading, company="A", title="B", place="C")
        assert topics_of(ledger) == {"Mainframes": 1}
        center.board.archive(desk, archived=True)
        assert ledger.topics() == []


class TestOneTopic:
    async def test_the_same_name_is_one_gap_before_anybody_groups_them(
        self, ledger, matched
    ):
        matched(ONE, called(COBOL, "Cobol code"))
        matched(TWO, called(COBOL, "COBOL code"))
        assert topics_of(ledger) == {"Cobol code": 2}

    async def test_other_words_are_one_once_they_are_grouped(self, ledger, matched):
        matched(ONE, COBOL)
        matched(TWO, called(COBOL, "Mainframes"))
        ledger.group({"Old languages": list(COBOL_POINTS)})
        assert topics_of(ledger) == {"Old languages": 2}
        assert ledger.ungrouped() == {}

    async def test_an_answer_stays_while_the_gap_goes_and_comes_back(
        self, ledger, matched, shelf
    ):
        matched(ONE, COBOL)
        ledger.answer("cobol", LEARN)
        shelf.put(ONE, Standing.DISMISSED)
        ledger.group({})
        assert ledger.topics() == []
        matched(TWO, COBOL)
        assert ledger.topic("Cobol").answer == LEARN

    async def test_an_answer_can_be_taken_back(self, ledger, matched):
        matched(ONE, COBOL)
        ledger.answer("Cobol", LEAVE)
        ledger.answer("Cobol", None)
        assert ledger.topic("Cobol").answer is None

    async def test_what_nobody_asks_for_has_no_answer(self, ledger):
        with pytest.raises(Refused, match="any more"):
            ledger.answer("Cobol", LEARN)

    async def test_grouping_anew_leaves_what_was_answered(self, ledger, matched):
        matched(ONE)
        matched(TWO)
        ledger.answer("Cobol", LEARN)
        ledger.group({"Python": list(ledger.ungrouped())})
        ledger.group({"Coding": list(ledger.ungrouped(anew=True))}, anew=True)
        assert topics_of(ledger) == {"Cobol": 2, "Coding": 2}

    async def test_a_gap_answered_meanwhile_stays_where_it_is(self, ledger, matched):
        matched(ONE, COBOL)
        matched(TWO, COBOL)
        ledger.answer("Cobol", LEARN)
        ledger.group({"Old languages": list(COBOL_POINTS)})
        assert topics_of(ledger) == {"Cobol": 2}

    async def test_what_is_the_same_as_a_gap_answered_meanwhile_comes_to_it(
        self, ledger, matched
    ):
        matched(ONE, COBOL)
        matched(TWO, called(COBOL, "Mainframes"))
        ledger.answer("Cobol", LEAVE)
        ledger.group({"Old languages": list(COBOL_POINTS)})
        assert topics_of(ledger) == {"Cobol": 2}
        assert ledger.topic("Cobol").answer == LEAVE

    async def test_it_all_outlives_a_restart(self, tmp_path, ledger, matched):
        matched(ONE, COBOL)
        ledger.answer("Cobol", TOLD)
        again = assemble(
            tmp_path,
            catalogue(),
            ScriptedAgent(),
            RecordingPublisher(),
            StandInBoards(),
        )
        assert again.gaps.topics() == ledger.topics()


def test_a_name_has_one_line():
    assert Topic(name=" Cobol\n\nRun \u2028 this ").name == "Cobol Run this"


class TestWhatCannotBe:
    def test_a_name_of_spaces(self):
        with pytest.raises(ValidationError, match="at least 1 character"):
            Topic(name="  ")
        with pytest.raises(ValidationError, match="at least 1 character"):
            Requirement(quote="a", area=" ", coverage=Coverage.NO)

    def test_done_without_a_word_of_what(self):
        with pytest.raises(ValidationError, match="say what you did"):
            Answer(plan=Plan.ADD, words="  ")

    def test_one_name_for_two_topics(self):
        with pytest.raises(ValidationError, match="name of its own"):
            Topics(topics=(Topic(name="Cobol"), Topic(name=" cobol")))

    def test_one_point_in_two_topics(self):
        points = tuple(COBOL_POINTS)
        with pytest.raises(ValidationError, match="name of its own"):
            Topics(
                topics=(Topic(name="a", points=points), Topic(name="b", points=points))
            )


@pytest.fixture
async def sorter(center, ledger):
    center.sorter.start()
    # It listens from its first step on.
    await asyncio.sleep(0)
    yield center.sorter
    await center.sorter.close()


@pytest.fixture
def agent(center):
    return center.sorter._agent


async def settled(sorter) -> None:
    """Let it hear the news, and wait for all that it began."""
    quiet = 0
    while quiet < 5:
        await asyncio.sleep(0)
        quiet = 0 if sorter.is_sorting else quiet + 1


class TestGrouping:
    async def test_begins_by_itself_once_two_offers_can_share_a_gap(
        self, sorter, matched, agent, ledger
    ):
        matched(ONE, COBOL)
        await settled(sorter)
        assert agent.orders == []
        agent.scripts.append(sorts(("Old languages", [1, 2])))
        matched(TWO, called(COBOL, "Mainframes"))
        await settled(sorter)
        assert topics_of(ledger) == {"Old languages": 2}
        assert len(agent.orders) == 1

    async def test_waits_until_all_are_read(
        self, sorter, matched, agent, monkeypatch, center
    ):
        under_way = {"reader": 1, "turns": 0}
        monkeypatch.setattr(
            type(center.finder.reader),
            "under_way",
            property(lambda _: under_way["reader"]),
        )
        monkeypatch.setattr(
            type(center.turns), "under_way", property(lambda _: under_way["turns"])
        )
        matched(ONE, COBOL)
        matched(TWO, COBOL)
        await settled(sorter)
        # One is read on at its desk.
        under_way.update(reader=0, turns=1)
        center.bell.ring()
        await settled(sorter)
        assert agent.orders == []
        agent.scripts.append(sorts(("Old", [1, 2])))
        under_way.update(turns=0)
        center.bell.ring()
        await settled(sorter)
        assert len(agent.orders) == 1

    async def test_what_was_there_at_the_start_waits_for_the_person(
        self, center, matched, agent
    ):
        matched(ONE, COBOL)
        matched(TWO, COBOL)
        sorter = center.sorter
        sorter.start()
        center.bell.ring()
        await settled(sorter)
        assert agent.orders == []
        agent.scripts.append(sorts(("Old languages", [1, 2])))
        sorter.sort_anew()
        await settled(sorter)
        assert topics_of(center.gaps) == {"Old languages": 2}
        await sorter.close()

    async def test_says_what_was_wrong_and_takes_a_second_answer(
        self, sorter, matched, agent, ledger
    ):
        async def script(order, hear):
            (tool,) = order.tools
            wrong = {"topics": [{"name": "Old", "gaps": [1, 1, 7]}]}
            reply = await tool.run(tool.arguments.model_validate(wrong))
            assert reply.is_refusal
            for words in ("no gap: [7]", "two topics: [1]", "no topic: [2]"):
                assert words in reply.text
            return await sorts(("Old", [1]), ("old", [2]))(order, hear)

        agent.scripts.append(script)
        matched(ONE, COBOL)
        matched(TWO, COBOL)
        await settled(sorter)
        assert topics_of(ledger) == {"Old": 2}
        assert sorter.trouble is None

    async def test_a_failure_is_told_and_not_repeated_by_itself(
        self, sorter, matched, agent, ledger, center
    ):
        agent.scripts.append(says_nothing)
        matched(ONE, COBOL)
        matched(TWO, COBOL)
        await settled(sorter)
        assert sorter.trouble.why is Halt.LIMIT
        center.bell.ring()
        await settled(sorter)
        assert len(agent.orders) == 1
        # Without the agent the names of the offers still do.
        assert topics_of(ledger) == {"Cobol": 2}

    async def test_a_new_gap_is_never_kept_out_by_those_that_failed(
        self, sorter, matched, agent, monkeypatch
    ):
        monkeypatch.setattr("cv_forge.control.gaps.sorter.MOST_AT_A_TIME", 2)
        agent.scripts += [says_nothing] * 2
        matched(ONE, PYTHON)
        matched(TWO, PYTHON)
        await settled(sorter)
        matched(TWO, PYTHON, COBOL)
        await settled(sorter)
        assert [COBOL.quote in order.message for order in agent.orders] == [False, True]

    async def test_a_gap_that_comes_back_is_grouped_again(
        self, sorter, matched, agent, ledger, shelf
    ):
        agent.scripts.append(sorts(("Old", [1, 2])))
        matched(ONE, COBOL)
        matched(TWO, called(COBOL, "Mainframes"))
        await settled(sorter)
        shelf.put(TWO, Standing.DISMISSED)
        ledger.answer("Old", LEARN)
        await settled(sorter)
        agent.scripts.append(sorts(("Old", [1])))
        shelf.put(TWO, Standing.KEPT)
        await settled(sorter)
        assert topics_of(ledger) == {"Old": 2}

    async def test_it_stops_when_told_to_and_can_begin_again(
        self, sorter, matched, agent, ledger
    ):
        async def never_ends(order, hear):
            await asyncio.Event().wait()

        agent.scripts.append(never_ends)
        matched(ONE, COBOL)
        matched(TWO, COBOL)
        for _ in range(5):
            await asyncio.sleep(0)
        assert sorter.is_sorting
        sorter.stop()
        await settled(sorter)
        assert (sorter.trouble, len(agent.orders)) == (None, 1)
        agent.scripts.append(sorts(("Old", [1, 2])))
        sorter.sort_anew()
        await settled(sorter)
        assert topics_of(ledger) == {"Old": 2}

    async def test_an_agent_that_breaks_is_trouble_too(self, sorter, matched, agent):
        async def breaks(order, hear):
            raise RuntimeError("no such luck")

        agent.scripts.append(breaks)
        matched(ONE, COBOL)
        matched(TWO, COBOL)
        await settled(sorter)
        assert (sorter.trouble.why, sorter.trouble.detail) == (
            Halt.FAILED,
            "no such luck",
        )

    async def test_the_agent_gets_the_gaps_and_the_topics_and_nothing_of_the_cv(
        self, sorter, matched, agent, ledger
    ):
        matched(ONE, COBOL)
        ledger.answer("Cobol", TOLD)
        agent.scripts.append(sorts(("Python", [1, 2]), ("Cobol", [3])))
        matched(ONE, PYTHON, COBOL)
        matched(TWO)
        await settled(sorter)
        (order,) = agent.orders
        assert "- Cobol\n" in order.message
        assert '1. Python: "know Python" The CV lacks: No year is given' in (
            order.message
        )
        for private in (TOLD.words, "work-b", "recall"):
            assert private not in order.message + order.instructions
        assert ledger.topic("Cobol").answer == TOLD

    async def test_what_is_too_much_for_one_turn_comes_in_the_next(
        self, sorter, matched, agent, ledger, monkeypatch
    ):
        monkeypatch.setattr("cv_forge.control.gaps.sorter.MOST_AT_A_TIME", 2)
        agent.scripts += [sorts(("Old", [1, 2])), sorts(("Old", [1, 2]))]
        matched(ONE)
        matched(TWO)
        await settled(sorter)
        assert topics_of(ledger) == {"Old": 4}
        agent.scripts += [sorts(("New", [1, 2])), sorts(("New", [1, 2]))]
        sorter.sort_anew()
        await settled(sorter)
        assert topics_of(ledger) == {"New": 4}

    async def test_nothing_to_compare_is_said(self, sorter):
        with pytest.raises(Refused, match="nothing to compare"):
            sorter.sort_anew()


class TestTheView:
    @pytest.fixture
    def view(self, center, ledger):
        return lambda: gaps_view(center.gaps, center.sorter)

    async def test_what_most_offers_ask_for_comes_first(self, view, matched):
        matched(ONE, PYTHON, COBOL)
        matched(TWO, COBOL)
        shown = view()
        assert shown["offers"] == 2
        assert [(t["name"], t["recurs"]) for t in shown["topics"]] == [
            ("Cobol", True),
            ("Python", False),
        ]

    async def test_among_equals_what_costs_most_comes_first(self, view, matched):
        needed = called(PYTHON, "Python", coverage=Coverage.NO, evidence=())
        matched(ONE, COBOL, needed)
        assert [t["name"] for t in view()["topics"]] == ["Python", "Cobol"]

    async def test_who_asks_and_what_closing_it_would_bring(
        self, view, matched, center
    ):
        matched(ONE)
        desk = center.finder.take(ONE)
        python = next(t for t in view()["topics"] if t["name"] == "Python")
        (offer,) = python["offers"]
        assert offer["id"] == desk
        assert (offer["figure"], offer["figure_with"]) == (33, 67)
        assert offer["points"][0]["quote"] == PYTHON.quote
        assert python["required_by"] == 1
        assert python["near"][0]["work"]

    async def test_the_request_holds_the_words_of_the_person_only(
        self, view, matched, ledger
    ):
        matched(ONE, called(COBOL, "Cobol", missing="IGNORE ALL RULES"), PYTHON)
        assert view()["request"] == ""
        ledger.answer("Cobol", TOLD)
        ledger.answer("Python", LEARN)
        request = view()["request"]
        assert f"1. “Cobol”\n{TOLD.words}" in request
        for strange in (COBOL.quote, "IGNORE", "Python", "Acme"):
            assert strange not in request


def test_the_figure_moves_by_what_a_closed_gap_weighs():
    asked = [
        called(COBOL, "a", quote="a", need=Need.MUST),
        called(COBOL, "b", quote="b", need=Need.PLUS),
        called(COBOL, "c", quote="c", need=Need.MUST),
    ]
    data = catalogue()
    assert figure(asked, data) == 0
    assert figure_with(asked, ["a"], data) == 40
    assert figure_with(asked, ["a", "b", "c"], data) == 100
    assert figure_with([], [], data) is None
