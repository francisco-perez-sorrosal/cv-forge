"""What is read from companies' job boards, and which jobs are kept."""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from cv_forge.control.finder.boards import KeptBoards
from cv_forge.control.finder.criteria import Criteria
from cv_forge.control.finder.plain_text import text_of
from cv_forge.control.finder.posting import Posting
from cv_forge.control.finder.sources import (
    Source,
    UnreadableError,
    listing_in,
    source_at,
)
from cv_forge.control.finder.watchlist import WATCHLIST
from tests.support.control_center import StandInBoards
from tests.support.job_boards import (
    TEXT,
    ashby,
    ashby_job,
    greenhouse,
    greenhouse_job,
    lever,
    lever_job,
)


def source(vendor: str) -> Source:
    return Source(vendor=vendor, token="acme", company="Acme")


def only(vendor: str, answer: bytes) -> Posting:
    (posting,) = listing_in(source(vendor), answer, lambda _: True).postings
    return posting


class TestReadingABoard:
    def test_ashby(self):
        found = only("ashby", ashby(ashby_job()))
        assert (found.id, found.company) == ("ashby:acme:one", "Acme")
        assert (found.pay, found.posted_on) == ("$200K – $300K", date(2026, 12, 1))
        assert found.text == TEXT

    def test_an_ashby_job_is_remote_only_when_it_says_so_itself(self):
        """The board's own flag is also set on jobs that are partly remote."""
        assert not only("ashby", ashby(ashby_job())).is_remote
        assert only("ashby", ashby(ashby_job(workplaceType="Remote"))).is_remote

    def test_greenhouse(self):
        html = (
            "<h2>You</h2><ul><li>Know C &amp; C++</li></ul><p>$200,000 - $300,000</p>"
        )
        found = only("greenhouse", greenhouse(greenhouse_job(html=html)))
        assert found.places == ("San Francisco, CA", "New York, NY")
        assert found.text == "You\n\n- Know C & C++\n\n$200,000 - $300,000"
        assert found.pay == "$200,000 – $300,000"

    def test_lever(self):
        found = only("lever", lever(lever_job()))
        assert found.places == ("San Francisco", "Seattle")
        assert "You will\n- Build\n- Ship" in found.text
        assert found.pay == "$200,000 – $300,000"

    def test_a_job_that_makes_no_sense_does_not_hide_the_others(self):
        answer = ashby({"id": 5}, ashby_job("two"))
        assert only("ashby", answer).id == "ashby:acme:two"

    def test_a_job_not_meant_for_the_public_is_left_out(self):
        listing = listing_in(
            source("ashby"), ashby(ashby_job(isListed=False)), lambda _: True
        )
        assert listing.postings == ()
        assert listing.ids == frozenset()

    @pytest.mark.parametrize("answer", [b"<html>", b'{"error": 1}', b'{"jobs":[{}]}'])
    def test_an_answer_that_is_no_list_of_jobs(self, answer):
        with pytest.raises(UnreadableError):
            listing_in(source("ashby"), answer, lambda _: True)

    def test_a_link_that_is_not_to_the_web_is_dropped(self):
        assert only("ashby", ashby(ashby_job(jobUrl="javascript:alert(1)"))).url == ""


class TestPlainText:
    def test_blocks_and_items_become_lines(self):
        html = "<div>One<br>two</div><ul><li><p>a</p></li><li>b</li></ul>"
        assert text_of(html) == "One\ntwo\n\n- a\n\n- b"

    def test_what_is_never_shown_is_not_read(self):
        html = "<p>Seen</p><script>if (a<b) go()</script><style>p{}</style><!-- x -->"
        assert text_of(html) == "Seen"

    def test_a_word_goes_on_across_a_change_of_looks(self):
        assert text_of("<b>re</b>train <i>models</i>") == "retrain models"


class TestTheBoardBehindALink:
    @pytest.mark.parametrize(
        ("link", "board"),
        [
            ("https://jobs.ashbyhq.com/acme/1f-2", "ashby:acme"),
            ("https://job-boards.greenhouse.io/acme/jobs/12", "greenhouse:acme"),
            ("https://jobs.lever.co/acme", "lever:acme"),
        ],
    )
    def test_is_found(self, link, board):
        assert source_at(link).id == board

    @pytest.mark.parametrize(
        "link",
        [
            "https://acme.com/jobs",
            "https://jobs.lever.co/",
            "https://evilashbyhq.com/a",
        ],
    )
    def test_is_not_guessed(self, link):
        with pytest.raises(ValueError, match="Paste a link"):
            source_at(link)

    def test_a_name_cannot_lead_to_another_address(self):
        with pytest.raises(ValueError, match="token"):
            source_at("https://jobs.lever.co/..%2F..%2Fadmin")


def job(title: str, *places: str, is_remote: bool = False) -> SimpleNamespace:
    return SimpleNamespace(title=title, places=places, is_remote=is_remote)


class TestWhatFits:
    @pytest.mark.parametrize(
        "found",
        [
            job("Agent Engineer", "San Francisco, CA"),
            job("Member of Technical Staff", "New York", "Palo Alto"),
            job("Research Scientists", "Remote - US", is_remote=True),
            job("Engineer", "Remote", is_remote=True),
        ],
        ids=lambda j: j.title,
    )
    def test_is_kept(self, found):
        assert Criteria().wants(found)

    @pytest.mark.parametrize(
        "found",
        [
            job("Sales Engineer", "San Francisco"),
            job("Recruiter", "San Francisco"),
            job("Software Engineer Intern", "San Francisco"),
            job("Agent Engineer", "London"),
            job("Agent Engineer", "Remote - Germany", is_remote=True),
        ],
        ids=lambda j: f"{j.title}, {j.places[0]}",
    )
    def test_is_not(self, found):
        assert not Criteria().wants(found)

    def test_a_word_counts_only_whole(self):
        """ "intern" is in "internal", and "SF" is in no city."""
        assert Criteria().wants(job("Engineer, Internal Tools", "SF"))

    def test_the_place_shown_is_the_one_looked_for(self):
        assert Criteria().place_of(job("", "New York", "Oakland, CA")) == "Oakland, CA"
        assert Criteria().place_of(job("", "Remote - US", is_remote=True)) == "Remote"

    def test_the_first_list_names_each_board_once(self):
        assert len({board.id.lower() for board in WATCHLIST}) == len(WATCHLIST)


@pytest.mark.anyio
class TestKeptAnswers:
    async def test_a_board_is_not_asked_again_within_the_time(self, tmp_path: Path):
        asked = StandInBoards(acme=b"[]")
        boards = KeptBoards(asked, tmp_path)
        hour = timedelta(hours=1)
        for _ in range(2):
            assert await boards.fetch(source("lever"), no_older_than=hour) == b"[]"
        assert asked.asked == ["acme"]
        (kept,) = tmp_path.iterdir()
        os.utime(kept, (0, 0))
        await boards.fetch(source("lever"), no_older_than=hour)
        assert asked.asked == ["acme", "acme"]

    async def test_a_spoilt_answer_is_asked_for_again(self, tmp_path: Path):
        boards = KeptBoards(StandInBoards(acme=b"[]"), tmp_path)
        (tmp_path / "lever-acme.json.gz").write_bytes(b"half")
        answer = await boards.fetch(source("lever"), no_older_than=timedelta(days=1))
        assert answer == b"[]"
