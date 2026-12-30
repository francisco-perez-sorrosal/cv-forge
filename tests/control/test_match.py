"""What an offer asks for, against the work that shows it."""

from __future__ import annotations

import pytest

from cv_forge.control.board import Refused
from cv_forge.control.exhibits import Exhibits
from cv_forge.control.match import closeness, figure, in_order, match
from cv_forge.control.match_view import ask_view, name_of, works_view
from cv_forge.control.offer import Coverage, Need, Requirement
from cv_forge.control.tailored import prints, public_cv
from tests.support.control_center import catalogue, statement

DATA = catalogue()
EXHIBITS = Exhibits(DATA)
RECALL = statement("Improved recall", DATA)
SERVED = statement("Served", DATA)


def asked(quote: str, *evidence: str, need: str = "must", **more) -> Requirement:
    coverage = more.pop("coverage", "yes" if evidence else "no")
    return Requirement(
        quote=quote, need=need, coverage=coverage, evidence=evidence, **more
    )


class TestTheMatch:
    def test_a_statement_is_shown_by_the_project_it_is_about(self):
        assert EXHIBITS.showing(RECALL).id == "proj-b"
        assert EXHIBITS.showing(RECALL).place

    def test_the_newest_work_comes_first(self):
        asks = [asked("a", SERVED), asked("b", RECALL)]
        found = [one.exhibit.id for one in match(asks, EXHIBITS).answering]
        assert found == ["proj-b", "proj-a"]

    def test_leads_are_what_answers_most_of_what_is_required(self):
        asks = [
            asked("a", RECALL),
            asked("b", RECALL, SERVED),
            asked("c", SERVED, need="plus"),
        ]
        assert match(asks, EXHIBITS).leads == ("proj-b", "proj-a")
        assert match(asks[:1], EXHIBITS).leads == ()

    def test_what_left_the_cv_data_shows_nothing(self):
        asks = [asked("a", "gone#1")]
        assert match(asks, EXHIBITS).answering == ()
        (source,) = ask_view(asks[0], DATA, EXHIBITS)["evidence"]
        assert (source["work"], source["can_be_picked"]) == (None, False)

    def test_a_list_of_skills_can_answer(self):
        (line, *_) = DATA.skill_lines.values()
        (work,) = works_view([asked("a", line.id)], EXHIBITS)
        assert work["name"] == line.label
        assert set(work["capabilities"]) <= set(line.keywords)


class TestComparing:
    def test_required_points_come_first_and_keep_their_order(self):
        asks = [asked("a", need="plus"), asked("b"), asked("c")]
        assert [r.quote for r in in_order(asks)] == ["b", "c", "a"]

    def test_a_gap_in_what_is_required_weighs_more(self):
        lacks_a_plus = [asked("a", RECALL), asked("b", need="plus")]
        lacks_a_must = [asked("a"), asked("b", RECALL, need="plus")]
        assert closeness(lacks_a_plus) > closeness(lacks_a_must)
        assert closeness([]) == 0


class TestTheFigure:
    @pytest.mark.parametrize(
        ("asks", "of_100"),
        [
            ([asked("a", RECALL), asked("b", RECALL)], 100),
            ([asked("a"), asked("b")], 0),
            ([asked("a", RECALL, coverage="partly")], 50),
            # What is required counts double.
            ([asked("a", RECALL), asked("b", need="plus")], 67),
            ([], None),
        ],
        ids=["all", "none", "in part", "all but a plus", "not read"],
    )
    def test_is_how_much_of_what_is_asked_is_shown(self, asks, of_100):
        assert figure(asks, DATA) == of_100

    def test_is_not_given_when_the_cv_data_lost_the_words(self):
        assert figure([asked("a", "work-a#reworded")], DATA) is None


class TestReadingsFromBefore:
    def test_a_point_without_a_name_goes_by_its_first_words(self):
        old = Requirement.model_validate(
            {"quote": "Ten years of work on large systems", "coverage": "no"}
        )
        assert old.need is Need.MUST
        assert name_of(old) == "Ten years of work on…"


class TestWhatTheCvPrints:
    def test_a_pick_a_cited_fact_and_a_listed_skill_are_printed(self):
        cv = public_cv(DATA)
        assert prints(cv, cv.picks[0], DATA)
        assert prints(cv, cv.summary[0].cites[0], DATA)
        python = next(
            line for line in DATA.skill_lines.values() if "Python" in line.keywords
        )
        assert prints(cv, python.id, DATA)
        assert not prints(cv.model_copy(update={"skills": ()}), python.id, DATA)

    def test_what_was_left_out_is_not(self):
        cv = public_cv(DATA)
        assert not prints(cv.model_copy(update={"picks": ()}), RECALL, DATA)


def test_a_reading_that_names_no_evidence_there_is_is_refused(board, desk):
    invented = asked("know Python", "work-nowhere", coverage=Coverage.YES)
    with pytest.raises(Refused, match="no statement or fact"):
        board.read_offer(desk, (invented,), company="", title="", place="")
