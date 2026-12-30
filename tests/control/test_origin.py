"""Where an offer comes from, and the offers a person brings."""

from __future__ import annotations

import pytest

from cv_forge.control.board import Refused
from cv_forge.control.conversation import Halt
from cv_forge.control.finder.find import Standing
from cv_forge.control.finder.origin import link_in, origin_at, origin_of
from cv_forge.control.finder.view import find_view
from tests.support.control_center import OFFER
from tests.support.finding import ONE, look, reading_ends, reads
from tests.support.job_boards import ashby, ashby_job

pytestmark = pytest.mark.anyio
NAMES = {"company": "Acme", "title": "Engineer", "place": "Madrid"}


@pytest.fixture
def scripts(center) -> list:
    return center.finder.reader._agent.scripts


class TestWhereItWas:
    async def test_an_offer_of_a_board_is_the_companys_own(self, finder):
        await look(finder)
        origin = origin_of(finder.shelf.find(ONE).posting)
        assert origin.label == "Company board"
        assert origin.words == "From Acme’s own job board, on Ashby"

    @pytest.mark.parametrize(
        ("link", "label"),
        [
            ("https://www.linkedin.com/jobs/view/42", "LinkedIn"),
            ("https://es.linkedin.com/jobs/view/42", "LinkedIn"),
            ("https://lnkd.in/abc", "LinkedIn"),
            ("https://news.ycombinator.com/item?id=1", "Hacker News"),
            ("https://notlinkedin.com/jobs/1", "notlinkedin.com"),
            ("https://jobs.lever.co/acme/1", "Company board"),
            ("https://www.acme.example/jobs", "acme.example"),
            ("", "Added by you"),
            ("https://[acme/jobs", "Added by you"),
        ],
    )
    def test_a_link_tells_the_site(self, link, label):
        assert origin_at(link, "Acme").label == label

    @pytest.mark.parametrize(
        ("words", "link"),
        [
            ("https://acme.example/jobs?id=1", "https://acme.example/jobs?id=1"),
            ("linkedin.com/jobs/view/42", "https://linkedin.com/jobs/view/42"),
            ("www.acme.example", "https://www.acme.example"),
            ("a recruiter", ""),
            ("Ana at Acme, ana.test", ""),
            ("javascript:alert(1)", ""),
            ("https://acme.example/ and more", ""),
        ],
    )
    def test_an_address_is_told_from_words(self, words, link):
        assert link_in(words) == link


class TestBringingOne:
    async def test_its_text_says_what_it_is_called(self, finder, scripts):
        scripts.append(reads(**NAMES))
        brought = finder.bring(OFFER, "https://www.linkedin.com/jobs/view/42")
        assert find_view(finder, brought)["title"] == "The offer you added"
        await reading_ends(finder)
        view = find_view(finder, brought)
        assert (view["title"], view["company"], view["place"]) == (
            "Engineer",
            "Acme",
            "Madrid",
        )
        assert (view["origin"], view["is_read"]) == ("LinkedIn", True)

    async def test_who_told_of_it_is_kept_in_their_words(self, finder, scripts):
        scripts.append(reads(**NAMES))
        view = find_view(finder, finder.bring(OFFER, " a recruiter "))
        assert (view["origin"], view["url"]) == ("a recruiter", "")
        assert view["whence"] == "Heard of from: a recruiter"

    @pytest.mark.parametrize(
        ("text", "whence", "reason"),
        [("  \n", "", "Paste the text"), (OFFER, "x" * 81, "a few words")],
    )
    async def test_what_cannot_be_kept_is_refused(self, finder, text, whence, reason):
        with pytest.raises(Refused, match=reason):
            finder.bring(text, whence)
        assert finder.shelf.finds() == []

    async def test_it_waits_when_claude_has_too_much_to_read(self, finder, boards):
        jobs = [ashby_job(f"job-{n}") for n in range(10)]
        boards.answers["acme"] = ashby(*jobs)
        await look(finder)
        finder.reader.read([find.posting.id for find in finder.shelf.finds()])
        brought = finder.bring(OFFER)
        assert finder.shelf.find(brought).standing is Standing.KEPT
        assert finder.reader.reading(brought) is None

    async def test_no_look_at_the_boards_takes_it_away(self, finder, scripts):
        scripts.append(reads(**NAMES))
        brought = finder.bring(OFFER)
        await reading_ends(finder)
        await look(finder)
        finder.shelf.change_search(finder.shelf.search)
        assert finder.shelf.find(brought).gone_at is None

    async def test_a_reading_without_a_title_is_no_reading(self, finder, scripts):
        scripts.append(reads())
        brought = finder.bring(OFFER)
        await reading_ends(finder)
        assert finder.reader.reading(brought).trouble.why is Halt.FAILED
        assert not finder.shelf.find(brought).is_read
