"""The web server: who gets in, what can be asked, what the page is sent."""

from __future__ import annotations

import asyncio
import json
import stat
from urllib.parse import quote

import httpx2
import pytest

from cv_forge.control.agent.prompt import READ_IT_AGAIN
from cv_forge.control.conversation import Author
from cv_forge.control.finder.find import Standing
from cv_forge.control.finder.view import Wanted
from cv_forge.control.gaps.topic import Plan
from cv_forge.control.tailored import Edit
from cv_forge.control.web.app import create_app
from cv_forge.control.web.guard import COOKIE, key_in
from tests.support.control_center import COBOL, OFFER
from tests.support.finding import ONE, look
from tests.support.job_boards import TEXT, ashby, ashby_job

pytestmark = pytest.mark.anyio
HOST = "127.0.0.1:8765"
KEY = "the-key"
HOME = f"http://{HOST}"
FOUND = "ashby:acme:a/b"


@pytest.fixture
def app(center):
    return create_app(center, key=KEY, hosts=frozenset({HOST}))


@pytest.fixture
async def stranger(app):
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url=HOME) as client:
        yield client


@pytest.fixture
async def browser(stranger):
    stranger.cookies.set(COOKIE, KEY)
    stranger.headers["origin"] = HOME
    return stranger


@pytest.fixture
def web(app):
    """What answers, to read its stream: the test client would wait for the end."""
    return next(r for r in app.routes if r.path == "/api/events").endpoint.__self__


class TestWhoGetsIn:
    @pytest.mark.parametrize(
        "path", ["/", "/api/catalogue", "/api/events", "/static/control.css"]
    )
    async def test_nothing_is_served_without_the_key(self, stranger, path):
        answer = await stranger.get(path)
        assert answer.status_code == 403
        assert "cv-forge control" in answer.text

    async def test_the_printed_address_signs_in_and_hides_the_key(self, stranger):
        answer = await stranger.get("/", params={"key": KEY})
        assert (answer.status_code, answer.headers["location"]) == (303, "/")
        cookie = answer.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=strict" in cookie
        assert (await stranger.get("/")).status_code == 200

    async def test_a_wrong_key_does_not(self, stranger):
        assert (await stranger.get("/", params={"key": "ñ"})).status_code == 403

    async def test_another_name_for_this_machine_gets_nothing(self, browser):
        answer = await browser.get("/", headers={"host": "evil.example:8765"})
        assert answer.status_code == 403

    @pytest.mark.parametrize("origin", ["https://evil.example", "null", ""])
    async def test_another_page_cannot_change_anything(self, browser, center, origin):
        answer = await browser.post(
            "/api/offers", json={"text": OFFER}, headers={"origin": origin}
        )
        assert answer.status_code == 403
        assert center.finder.shelf.finds() == []

    async def test_every_answer_forbids_foreign_content(self, browser, stranger):
        for path in ("/", "/nothing"):
            policy = (await browser.get(path)).headers["content-security-policy"]
            assert "default-src 'none'" in policy and "unsafe" not in policy

    def test_the_key_outlives_a_restart_and_is_private(self, tmp_path):
        path = tmp_path / "home" / "key"
        assert key_in(path) == key_in(path)
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


class TestCommands:
    async def test_adding_an_offer_starts_its_reading(self, browser, finder):
        body = {"text": OFFER, "whence": "a recruiter"}
        answer = await browser.post("/api/offers", json=body)
        assert answer.status_code == 201
        assert finder.reader.is_reading(answer.json()["id"])

    async def test_a_change_by_hand(self, browser, board, desk):
        body = {"do": "change", "on": 1, "edit": {"publications": []}}
        answer = await browser.post(f"/api/offers/{desk}", json=body)
        assert answer.status_code == 200
        assert board.cv(desk).publications == ()
        assert board.messages(desk)[-1].by is Author.YOU

    async def test_a_refusal_comes_with_its_reason(self, browser, desk):
        body = {"do": "change", "on": 7, "edit": {}}
        answer = await browser.post(f"/api/offers/{desk}", json=body)
        assert answer.status_code == 409
        assert "in the meantime" in answer.json()["error"]

    @pytest.mark.parametrize(
        "body",
        [
            {"do": "format_the_disk"},
            {"do": "undo", "on": 1, "twice": True},
            {"do": "change", "on": 1, "edit": {"headline": "CEO"}},
        ],
    )
    async def test_what_is_not_a_command_is_not_carried_out(self, browser, desk, body):
        answer = await browser.post(f"/api/offers/{desk}", json=body)
        assert answer.status_code == 422

    async def test_an_offer_that_is_not_there(self, browser):
        answer = await browser.post("/api/offers/none", json={"do": "undo", "on": 1})
        assert answer.status_code == 409

    async def test_files_of_an_approved_version(self, browser, desk):
        approve = {"do": "approve", "revision": 1}
        assert (
            await browser.get(f"/api/offers/{desk}/files/version-1/pdf")
        ).status_code == 409
        await browser.post(f"/api/offers/{desk}", json=approve)
        pdf = await browser.get(f"/api/offers/{desk}/files/version-1/pdf")
        assert 'filename="Ana_Test_CV.pdf"' in pdf.headers["content-disposition"]
        source = await browser.get(f"/api/offers/{desk}/files/version-1/source")
        assert source.content == b"source"
        for wrong in ("content.json", "%2e%2e"):
            answer = await browser.get(f"/api/offers/{desk}/files/version-1/{wrong}")
            assert answer.status_code in (404, 409)

    async def test_pages_are_served_by_their_content(self, browser, board, desk):
        made = await board.proof(board.cv(desk))
        page = await browser.get(f"/api/proofs/{made.digest}/2")
        assert (page.content, page.headers["content-type"]) == (
            b"page two",
            "image/png",
        )
        assert (await browser.get(f"/api/proofs/{made.digest}/3")).status_code == 409


class TestTheFinder:
    @pytest.fixture
    async def found(self, finder, boards):
        boards.answers["acme"] = ashby(ashby_job("a/b"))
        await look(finder)
        return "/api/finds/" + quote(FOUND, safe="")

    async def test_an_offer_found_is_shown_in_full(self, browser, found):
        answer = await browser.get(found)
        assert (answer.json()["company"], answer.json()["text"]) == ("Acme", TEXT)

    async def test_it_is_put_away_and_not_taken_for_a_desk(self, browser, found):
        body = {"do": "put", "standing": "dismissed"}
        assert (await browser.post(found, json=body)).status_code == 200
        assert (await browser.get(found)).json()["standing"] == "dismissed"
        body = {"do": "put", "standing": "taken"}
        assert (await browser.post(found, json=body)).status_code == 422

    async def test_taking_it_says_which_desk(self, browser, center, found):
        answer = await browser.post(found, json={"do": "take"})
        assert answer.json() == {"desk": center.board.desks()[0].offer.id}
        await center.turns.close()

    async def test_one_that_is_not_there(self, browser):
        assert (await browser.get("/api/finds/none")).status_code == 409

    @pytest.mark.parametrize(
        ("body", "status", "words"),
        [
            ({"do": "add_board", "link": "https://acme.com"}, 409, "Paste a link"),
            ({"do": "add_board", "link": "https://lever.co/no"}, 409, "no board"),
            ({"do": "add_board", "link": "https://lever.co/.."}, 409, "no company"),
            ({"do": "read", "ids": []}, 422, "ids"),
        ],
    )
    async def test_a_refusal_has_a_reason(self, browser, body, status, words):
        answer = await browser.post("/api/finds", json=body)
        assert answer.status_code == status
        assert words in answer.json()["error"]

    async def test_the_shelf_is_sent_only_to_who_looks_at_it(self, web, found):
        stream = web._stream(None, Wanted())
        async with asyncio.timeout(5):
            sent = [await anext(stream) for _ in range(4)]
        await stream.aclose()
        named = [event["event"] for event in sent]
        assert named == ["gaps", "pipeline", "search", "finds"]
        assert json.loads(sent[3]["data"])["found_in_all"] == 1

    async def test_a_part_of_the_shelf_that_makes_no_sense(self, browser):
        answer = await browser.get("/api/events", params={"sheet": "find", "most": "x"})
        assert answer.status_code == 422

    async def test_who_follows_an_offer_hears_that_it_got_a_cv(
        self, web, center, found
    ):
        center.turns.read_offer = lambda desk: None
        stream = web._stream(FOUND)
        async with asyncio.timeout(5):
            sent = [await anext(stream) for _ in range(3)]
            assert [event["event"] for event in sent] == ["gaps", "pipeline", "find"]
            desk = center.finder.take(FOUND)
            sent = [await anext(stream) for _ in range(2)]
        await stream.aclose()
        assert json.loads(sent[1]["data"])["desk"] == desk


class TestTheGaps:
    @pytest.fixture
    async def matched(self, finder):
        await look(finder)
        finder.shelf.put(ONE, Standing.KEPT)
        finder.shelf.record(ONE, (COBOL,))

    async def test_an_answer_is_kept_and_taken_back(self, browser, center, matched):
        body = {"do": "answer", "topic": "cobol", "answer": {"plan": "learn"}}
        assert (await browser.post("/api/gaps", json=body)).status_code == 200
        assert center.gaps.topic("Cobol").answer.plan is Plan.LEARN
        body["answer"] = None
        assert (await browser.post("/api/gaps", json=body)).status_code == 200
        assert center.gaps.topic("Cobol").answer is None

    async def test_an_offer_is_read_again_where_it_stands(
        self, browser, center, finder, matched
    ):
        body = {"do": "read_again", "topic": "cobol"}
        assert (await browser.post("/api/gaps", json=body)).status_code == 200
        assert finder.reader.is_reading(ONE)
        await finder.reader.close()
        said = []
        center.turns.read_offer = lambda desk: None
        center.turns.say = lambda desk, words: said.append((desk, words))
        desk = finder.take(ONE)
        assert (await browser.post("/api/gaps", json=body)).status_code == 200
        assert said == [(desk, READ_IT_AGAIN)]

    @pytest.mark.parametrize(
        ("body", "status", "words"),
        [
            ({"do": "sort_anew"}, 409, "nothing to compare"),
            ({"do": "read_again", "topic": "none"}, 409, "any more"),
            (
                {"do": "answer", "topic": "cobol", "answer": {"plan": "add"}},
                422,
                "say what you did",
            ),
        ],
    )
    async def test_a_refusal_has_a_reason(self, browser, matched, body, status, words):
        answer = await browser.post("/api/gaps", json=body)
        assert answer.status_code == status
        assert words in answer.json()["error"]


class TestStream:
    async def test_sends_what_is_so_then_only_what_changed(self, web, center, desk):
        await center.board.proof(center.board.cv(desk))
        stream = web._stream(desk)
        async with asyncio.timeout(5):
            first = {(await anext(stream))["event"] for _ in range(4)}
            assert first == {"gaps", "pipeline", "desk", "turn"}
            center.board.change(desk, Edit(publications=()), Author.YOU, on=1)
            sent = [await anext(stream) for _ in range(2)]
            assert [event["event"] for event in sent] == ["pipeline", "desk"]
            assert json.loads(sent[1]["data"])["cv"]["publications"] == []
        await stream.aclose()
        assert center.bell._watchers == set()

    async def test_ends_when_the_server_does(self, web, center):
        stream = web._stream(None)
        for _ in range(2):
            await anext(stream)
        center.bell.close()
        async with asyncio.timeout(5):
            assert [event async for event in stream] == []

    async def test_an_unknown_offer_has_no_stream(self, browser):
        answer = await browser.get("/api/events", params={"offer": "none"})
        assert answer.status_code == 409
