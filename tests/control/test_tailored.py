"""What a tailored CV may hold, and what it prints."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from cv_forge.control.catalogue import Catalogue
from cv_forge.control.tailored import (
    Difference,
    Edit,
    Sentence,
    TailoredCv,
    difference,
    missing_roles,
    printed,
    problems,
    public_cv,
)
from cv_forge.render.renderers import CONTACT_STAND_IN
from cv_forge.render.two_page.content import two_page_content
from tests.support.control_center import statement


@pytest.fixture
def public(catalogue: Catalogue) -> TailoredCv:
    return public_cv(catalogue)


def says(text: str, *cites: str) -> Edit:
    return Edit(summary=(Sentence(text=text, cites=cites),))


class TestCatalogue:
    def test_an_id_survives_new_statements_and_not_new_words(self, catalogue):
        project = catalogue.resume.work[1].projects[0]
        before = statement("Improved recall", catalogue)
        project.achievements.insert(0, "Something new.")
        assert before in Catalogue(catalogue.resume, catalogue.public).statements
        project.achievements[1] = "Improved recall by 6%."
        assert before not in Catalogue(catalogue.resume, catalogue.public).statements

    def test_a_labelled_highlight_is_offered_once(self, catalogue):
        said = [s for s in catalogue.statements.values() if "two teams" in s.text]
        assert [(s.text, s.unlabelled) for s in said] == [
            ("Advisory: Guided two teams.", False),
            ("Guided two teams.", True),
        ]

    def test_no_statement_is_empty(self, catalogue):
        assert all(s.text for s in catalogue.statements.values())

    def test_facts_hold_dates_and_counts_a_summary_may_state(self, catalogue):
        said = " | ".join(fact.text for fact in catalogue.facts.values())
        assert "2 papers" in said
        assert "Engineer, Acme Inc., 2022 to 2024" in said
        assert "On Tests, 2019, cited 150 times" in said


class TestStart:
    def test_the_first_version_prints_the_public_cv(self, catalogue, public):
        assert problems(public, catalogue) == []
        assert printed(public, catalogue) == two_page_content(
            catalogue.resume, catalogue.public, CONTACT_STAND_IN
        )


class TestWhatIsRefused:
    @pytest.mark.parametrize(
        ("edit", "reason"),
        [
            pytest.param(
                {"picks": ["proj-b#00000"]},
                'no statement "proj-b#00000"',
                id="invented statement",
            ),
            pytest.param({"patents": ["p"]}, 'no patent "p"', id="invented patent"),
            pytest.param(
                {"publications": ["p"]}, 'no publication "p"', id="invented paper"
            ),
            pytest.param({"education": ["e"]}, 'no degree "e"', id="invented degree"),
            pytest.param(
                {"skills": [{"label": "Languages", "keywords": ["Cobol"]}]},
                'no skill "Cobol"',
                id="invented skill",
            ),
            pytest.param(
                {"skills": [{"label": "Expert in", "keywords": ["Python"]}]},
                'no skill label "Expert in"',
                id="label that claims more",
            ),
            pytest.param(
                {"publications": ["pub-a", "pub-a"]},
                '"On Tests" is there twice',
                id="paper listed twice",
            ),
            pytest.param(
                {"summary": [{"text": "Good.", "cites": ["nothing"]}]},
                'no statement or fact "nothing"',
                id="source that does not exist",
            ),
        ],
    )
    def test_a_name_the_data_lacks(self, catalogue, public, edit, reason):
        after = Edit.model_validate(edit).applied_to(public)
        assert any(reason in problem for problem in problems(after, catalogue))

    def test_a_figure_its_sources_do_not_state(self, catalogue, public):
        recall = statement("Improved recall", catalogue)
        invented = says("Improved recall by 47% in 2 teams.", recall)
        (problem,) = problems(invented.applied_to(public), catalogue)
        assert problem.startswith("47%, 2: not in what this sentence cites")

    def test_a_figure_its_sources_state_passes(self, catalogue, public):
        recall = statement("Improved recall", catalogue)
        edit = says(
            "Improved recall by 5% as an engineer since 2022.", recall, "work-b"
        )
        assert problems(edit.applied_to(public), catalogue) == []

    @pytest.mark.parametrize(
        "claim",
        [
            "Led 5 teams.",
            "Raised $5 million.",
            "Led forty people.",
            "Tripled recall.",
        ],
    )
    def test_a_figure_of_something_else(self, catalogue, public, claim):
        recall = statement("Improved recall by 5%", catalogue)
        (problem,) = problems(says(claim, recall).applied_to(public), catalogue)
        assert "not in what this sentence cites" in problem

    def test_a_number_may_be_written_as_a_word(self, catalogue, public):
        papers = catalogue.facts["count#papers"]
        assert papers.text == "2 papers"
        edit = says("Wrote two papers.", papers.id)
        assert problems(edit.applied_to(public), catalogue) == []

    def test_a_sentence_of_spaces(self):
        with pytest.raises(ValidationError):
            Sentence(text="  ", cites=("work-b",))

    def test_the_same_words_with_and_without_their_label(self, catalogue, public):
        twins = [s.id for s in catalogue.statements.values() if "teams" in s.text]
        (problem,) = problems(Edit(picks=tuple(twins)).applied_to(public), catalogue)
        assert "is already said by" in problem

    def test_a_sentence_without_a_source(self):
        with pytest.raises(ValidationError):
            Sentence(text="Loved by all.", cites=())


class TestWhateverPassesPrints:
    """What the board saves has to open again: nothing may fail later."""

    def test_a_phrase_that_stands_only_inside_a_longer_one(self, catalogue, public):
        recall = statement("Improved recall", catalogue)
        edit = Edit(picks=(*public.picks,), bold=("Improved recall", "recall"))
        after = edit.applied_to(public)
        assert recall in after.picks
        assert problems(after, catalogue) == []
        assert printed(after, catalogue)

    def test_only_jobs_the_public_cv_tells_in_a_line(self, catalogue, public):
        served = statement("Served", catalogue)
        after = Edit(picks=(served,)).applied_to(public)
        assert problems(after, catalogue) == []
        assert printed(after, catalogue)["experience"]


class TestEdit:
    def test_a_part_left_out_stays(self, catalogue, public):
        after = Edit(publications=()).applied_to(public)
        assert after == public.model_copy(update={"publications": ()})

    def test_what_is_said_of_a_dropped_pick_goes_with_it(self, catalogue, public):
        kept, dropped = public.picks[0], public.named[0]
        with_reasons = Edit(reasons={kept: "tool", dropped: "result"})
        after = Edit(picks=(kept,)).applied_to(with_reasons.applied_to(public))
        assert (after.named, after.reasons) == ((), {kept: "tool"})

    def test_an_unknown_part_is_an_error(self):
        with pytest.raises(ValidationError):
            Edit.model_validate({"headline": "Chief Everything Officer"})


class TestPrinting:
    def test_part_of_a_project_prints_under_its_name(self, catalogue, public):
        used = statement("Used by many", catalogue)
        others = tuple(p for p in public.picks if not p.startswith("proj-own"))
        content = printed(Edit(picks=(used, *others)).applied_to(public), catalogue)
        (project,) = content["experience"][0]["teams"][0]["projects"]
        assert project["name"] == "Tool"
        assert "".join(run["text"] for run in project["text"]) == "Used by many."

    def test_jobs_print_newest_first_whatever_the_order_of_picks(
        self, catalogue, public
    ):
        turned = Edit(picks=public.picks[::-1]).applied_to(public)
        titles = [job["period"] for job in printed(turned, catalogue)["experience"]]
        assert titles == ["2025–Now", "2022–2024"]

    def test_an_emphasis_whose_words_are_gone_is_left_out(self, catalogue, public):
        edit = Edit(bold=("recall", "rocket science"))
        assert "rocket science" not in str(printed(edit.applied_to(public), catalogue))

    def test_a_job_left_out_is_named(self, catalogue, public):
        first = Edit(picks=public.picks[:1]).applied_to(public)
        assert missing_roles(first, catalogue) == ["work-b", "work-a"]


class TestDifference:
    def test_tells_what_came_what_went_and_what_moved(self, catalogue, public):
        new = statement("Built a ranker", catalogue)
        after = Edit(picks=(*public.picks[1:][::-1], new), bold=("recall",))
        found = difference(public, after.applied_to(public))
        assert (found.added, found.dropped) == ((new,), (public.picks[0],))
        assert found.reordered and not found.summary
        assert found.details == ("Emphasis",)

    def test_nothing_changed(self, public):
        assert difference(public, public) == Difference((), (), False, False, ())
