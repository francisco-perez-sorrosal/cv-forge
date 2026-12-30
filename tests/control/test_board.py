"""The board: one way to change an offer, for the person and for the agent."""

from __future__ import annotations

import asyncio
import json
import stat
from pathlib import Path

import pytest

from cv_forge.control.board import Board, Refused
from cv_forge.control.catalogue import Catalogue
from cv_forge.control.conversation import Author
from cv_forge.control.finder.find import Standing
from cv_forge.control.offer import Coverage, Requirement
from cv_forge.control.press import Unprintable
from cv_forge.control.store import SCHEMA_VERSION, Store
from cv_forge.control.tailored import Edit, Sentence
from tests.support.control_center import (
    COBOL,
    NO_PROGRAM,
    PYTHON,
    TOO_LONG,
    control_center,
)

pytestmark = pytest.mark.anyio
NEW_WORDS = "Builds rankers."


def summary(text: str) -> Edit:
    return Edit(summary=(Sentence(text=text, cites=("work-b",)),))


def read(board: Board, desk: str, *requirements: Requirement) -> None:
    board.read_offer(
        desk, requirements, company="Acme", title="Engineer", place="Madrid"
    )


class TestOffers:
    def test_an_offer_starts_from_the_public_cv(self, board, desk, catalogue):
        assert board.desk(desk).offer.name == "New offer"
        assert tuple(board.cv(desk).picks) == tuple(catalogue.public_picks())

    def test_reading_names_the_offer_and_keeps_what_it_asks(self, board, desk):
        read(board, desk, PYTHON, COBOL)
        found = board.desk(desk)
        assert found.offer.name == "Engineer, Acme"
        assert found.requirements == (PYTHON, COBOL)

    def test_a_quote_may_differ_only_in_spaces_and_capitals(self, board, desk):
        across_lines = Requirement(quote="python and have built", coverage=Coverage.NO)
        read(board, desk, across_lines)

    @pytest.mark.parametrize(
        ("requirements", "reason"),
        [
            pytest.param(
                [Requirement(quote="ten years of Rust", coverage=Coverage.NO)],
                'does not say "ten years of Rust"',
                id="invented quote",
            ),
            pytest.param([COBOL, COBOL], "listed twice", id="listed twice"),
            pytest.param(
                [PYTHON.model_copy(update={"evidence": ("proj-x#1",)})],
                'no statement or fact "proj-x#1"',
                id="invented evidence",
            ),
        ],
    )
    def test_a_wrong_reading_is_refused_whole(self, board, desk, requirements, reason):
        with pytest.raises(Refused, match=reason):
            read(board, desk, *requirements)
        assert board.desk(desk).requirements == ()

    def test_three_points_decide_a_job_at_most(self, board, desk):
        read(board, desk, PYTHON, COBOL)
        board.decide(desk, (COBOL.quote, "not in the list"))
        assert board.desk(desk).decisive == (COBOL.quote,)
        with pytest.raises(Refused, match="3 at most"):
            board.decide(desk, ("a", "b", "c", "d"))

    def test_a_second_reading_may_not_drop_what_the_person_marked(self, board, desk):
        read(board, desk, PYTHON, COBOL)
        board.decide(desk, (PYTHON.quote,))
        longer = PYTHON.model_copy(update={"quote": "You know Python"})
        with pytest.raises(Refused, match='marked "know Python"'):
            read(board, desk, longer, COBOL)
        read(board, desk, PYTHON)
        assert board.desk(desk).decisive == (PYTHON.quote,)


class TestVersions:
    def test_a_change_makes_a_version_and_says_so(self, board, desk):
        made = board.change(
            desk, summary(NEW_WORDS), Author.CLAUDE, on=1, because="Shorter"
        )
        assert (made.number, made.parent) == (2, 1)
        said = board.messages(desk)[-1]
        assert (said.kind, said.revision, said.because) == ("changed", 2, "Shorter")

    def test_a_change_that_changes_nothing_leaves_no_trace(self, board, desk):
        same = Edit(picks=board.cv(desk).picks)
        assert board.change(desk, same, Author.YOU, on=1) is None
        assert (board.desk(desk).current, board.messages(desk)) == (1, [])

    def test_a_change_to_an_old_version_is_refused(self, board, desk):
        board.change(desk, summary(NEW_WORDS), Author.YOU, on=1)
        with pytest.raises(Refused, match="in the meantime"):
            board.change(desk, summary("Other words."), Author.CLAUDE, on=1)

    @pytest.mark.parametrize("by", Author)
    def test_nobody_can_add_a_claim_the_data_lacks(self, board, desk, by):
        with pytest.raises(Refused, match="40"):
            board.change(desk, summary("Led 40 people."), by, on=1)
        assert board.desk(desk).current == 1

    def test_undo_and_redo_walk_the_same_line(self, board, desk):
        board.change(desk, summary("First."), Author.YOU, on=1)
        board.change(desk, summary("Second."), Author.YOU, on=2)
        steps = ((board.undo, 3, 2), (board.undo, 2, 1), (board.redo, 1, 2))
        for step, shown, expected in steps:
            step(desk, on=shown)
            assert board.desk(desk).current == expected
        board.undo(desk, on=2)
        with pytest.raises(Refused, match="first version"):
            board.undo(desk, on=1)

    def test_undo_means_the_version_that_was_on_the_screen(self, board, desk):
        board.change(desk, summary("First."), Author.YOU, on=1)
        board.change(desk, summary("Second."), Author.CLAUDE, on=2)
        with pytest.raises(Refused, match="in the meantime"):
            board.undo(desk, on=2)
        assert board.desk(desk).current == 3

    def test_a_change_after_an_undo_starts_a_new_line(self, board, desk):
        board.change(desk, summary("First."), Author.YOU, on=1)
        board.undo(desk, on=2)
        board.change(desk, summary("Second."), Author.YOU, on=1)
        assert board.lineage(board.desk(desk)) == {1, 3}
        with pytest.raises(Refused):
            board.redo(desk, on=3)

    def test_a_statement_that_left_the_data_can_be_taken_out(self, tmp_path):
        """One stale pick must not block every other edit."""
        board = control_center(tmp_path).board
        desk = board.add_offer("An offer").offer.id
        data = board.catalogue.resume.model_copy(deep=True)
        data.work[0].projects[0].achievements = ["Used by all.", "And more."]
        board.catalogue = Catalogue(data, board.catalogue.public)
        assert isinstance(board.peek_proof(board.cv(desk)), Unprintable)
        board.change(desk, summary(NEW_WORDS), Author.YOU, on=1)
        known = [i for i in board.cv(desk).picks if i in board.catalogue.statements]
        board.change(desk, Edit(picks=tuple(known)), Author.YOU, on=2)
        assert len(known) == len(board.cv(desk).picks)


class TestFinishing:
    async def test_words_of_the_agent_wait_for_the_person(self, board, desk):
        board.change(desk, summary(NEW_WORDS), Author.CLAUDE, on=1)
        assert board.unvouched(board.desk(desk), board.cv(desk)) == [NEW_WORDS]
        with pytest.raises(Refused, match="wait for you"):
            await board.approve(desk, 2)
        board.vouch(desk, NEW_WORDS, vouched=True)
        await board.approve(desk, 2)
        assert board.desk(desk).approval.revision == 2

    async def test_words_the_person_typed_or_published_do_not_wait(self, board, desk):
        await board.approve(desk, 1)
        board.change(desk, summary(NEW_WORDS), Author.YOU, on=1)
        await board.approve(desk, 2)

    async def test_an_approved_cv_keeps_its_files_and_the_offer(self, board, desk):
        await board.approve(desk, 1)
        kept = board.files.find(desk, "version-1")
        assert kept.stem == "Ana_Test_CV"
        assert kept.pdf.read_bytes().startswith(b"typst: ")
        assert "Acme seeks" in (kept.folder / "offer.txt").read_text()

    async def test_a_version_approved_again_keeps_the_first_copy(self, board, desk):
        """The CV data may have changed since, and the first may have been sent."""
        await board.approve(desk, 1)
        first = board.files.find(desk, "version-1").pdf
        first.write_bytes(b"as it was sent")
        await board.approve(desk, 1)
        assert board.desk(desk).approval.folder == "version-1-2"
        assert first.read_bytes() == b"as it was sent"

    async def test_an_application_remembers_what_was_sent(self, board, desk):
        await board.approve(desk, 1)
        board.mark_applied(desk, applied=True)
        board.change(desk, summary(NEW_WORDS), Author.YOU, on=1)
        await board.approve(desk, 2)
        found = board.desk(desk)
        assert (found.sent.revision, found.approval.revision) == (1, 2)

    async def test_a_change_during_the_approval_is_kept(self, board, desk):
        """The typesetting takes a while, and nobody has to wait for it."""
        approving = asyncio.create_task(board.approve(desk, 1))
        await asyncio.sleep(0)
        board.change(desk, summary(NEW_WORDS), Author.YOU, on=1)
        await approving
        found = board.desk(desk)
        assert (found.current, found.approval.revision) == (2, 1)

    @pytest.mark.parametrize("words", [TOO_LONG, NO_PROGRAM])
    async def test_what_does_not_print_is_not_approved(self, board, desk, words):
        board.change(desk, summary(words), Author.YOU, on=1)
        with pytest.raises(Refused):
            await board.approve(desk, 2)
        assert board.desk(desk).approval is None

    async def test_an_old_version_is_not_approved_by_mistake(self, board, desk):
        board.change(desk, summary(NEW_WORDS), Author.YOU, on=1)
        with pytest.raises(Refused, match="Read it once more"):
            await board.approve(desk, 1)

    def test_an_application_needs_an_approved_cv(self, board, desk):
        with pytest.raises(Refused, match="Approve a version first"):
            board.mark_applied(desk, applied=True)


class TestStorage:
    def test_only_the_owner_can_read_it(self, center, tmp_path: Path):
        mode = (tmp_path / "control.db").stat().st_mode
        assert stat.S_IMODE(mode) == 0o600

    def test_everything_is_there_after_a_restart(self, tmp_path):
        first = control_center(tmp_path).board
        desk = first.add_offer("An offer").offer.id
        first.change(desk, summary(NEW_WORDS), Author.YOU, on=1)
        again = control_center(tmp_path).board
        assert again.desk(desk) == first.desk(desk)
        assert again.cv(desk) == first.cv(desk)
        assert again.messages(desk) == first.messages(desk)

    def test_data_of_a_newer_program_is_left_alone(self, tmp_path):
        store = Store(tmp_path / "control.db")
        store._db.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
        store.close()
        with pytest.raises(RuntimeError, match=f"version {SCHEMA_VERSION + 1}"):
            Store(tmp_path / "control.db")

    def test_data_of_the_first_program_is_brought_up_to_date(self, tmp_path):
        first = control_center(tmp_path).board
        desk = first.add_offer("An offer")
        # What the first program did not have.
        for table in ("finds", "notes"):
            first._store._db.execute(f"DROP TABLE {table}")
        first._store._db.execute("PRAGMA user_version = 1")
        again = control_center(tmp_path)
        assert again.board.desks() == [desk]
        assert again.finder.shelf.finds() == []

    @pytest.mark.parametrize(
        ("standing", "requirements"), [("later", []), ("open", [PYTHON])]
    )
    def test_offers_put_off_or_read_before_are_the_persons_own_now(
        self, tmp_path, standing, requirements
    ):
        shelf = control_center(tmp_path).finder.shelf
        find = shelf.bring("know Python")
        asked = [r.model_dump(mode="json") for r in requirements]
        shelf._store._db.execute(
            "UPDATE finds SET find ="
            " json_set(find, '$.standing', ?, '$.requirements', json(?))",
            (standing, json.dumps(asked)),
        )
        shelf._store._db.execute("PRAGMA user_version = 2")
        (again,) = control_center(tmp_path).finder.shelf.finds()
        assert again.standing is Standing.KEPT
        assert again.requirements == tuple(requirements)
        assert again.posting == find.posting

    def test_a_write_that_fails_half_way_leaves_nothing(self, tmp_path, board, desk):
        store = board._store
        with pytest.raises(ZeroDivisionError), store.together():
            store.save_desk(board.desk(desk).model_copy(update={"current": 9}))
            raise ZeroDivisionError
        assert board.desk(desk).current == 1
