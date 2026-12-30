"""Putting an approved CV behind a link, and taking it down."""

from __future__ import annotations

import asyncio
import json
import os
import tomllib
from pathlib import Path

import httpx2
import pytest
from pydantic import ValidationError

from cv_forge.control import links
from cv_forge.control.board import Refused
from cv_forge.control.conversation import Author
from cv_forge.control.links import (
    Link,
    LinkState,
    PublishingError,
    Site,
    Visibility,
    WasmerPublisher,
    private_address,
    public_address,
    write_site,
)
from cv_forge.control.tailored import Edit
from tests.support.control_center import (
    OFFER,
    RecordingPublisher,
    control_center,
)

pytestmark = pytest.mark.anyio
SITE = Site(
    page="<h1>Ana</h1> build-1", pdf=b"%PDF", pdf_name="Ana.pdf", build="build-1"
)
PRIVATE = Link(
    app="cv-abc123", visibility=Visibility.PRIVATE, path="secret", revision=1
)
PUBLIC = Link(app="cv-ana-test", visibility=Visibility.PUBLIC, revision=1)


@pytest.fixture
def publisher() -> RecordingPublisher:
    return RecordingPublisher()


@pytest.fixture
async def approved(tmp_path, publisher):
    center = control_center(tmp_path, publisher=publisher)
    desk = center.board.add_offer(OFFER).offer.id
    await center.board.approve(desk, 1)
    return center, desk


class TestLinks:
    async def test_a_private_link_tells_nothing_and_asks_not_to_be_listed(
        self, approved, publisher
    ):
        center, desk = approved
        await center.publishing.publish(desk, Visibility.PRIVATE, "")
        await center.publishing.close()
        (link,) = center.board.desk(desk).links
        assert link.state is LinkState.LIVE
        assert link.url == f"https://{link.app}.wasmer.app/{link.path}/"
        assert len(link.path) >= 20
        page = publisher.sites[link.app].page
        assert "noindex" in page and "Ana Test" in page

    async def test_a_public_page_has_the_name_the_person_chose(
        self, approved, publisher
    ):
        center, desk = approved
        await center.publishing.publish(desk, Visibility.PUBLIC, "Ana Test")
        await center.publishing.close()
        assert center.board.desk(desk).links[0].url == "https://cv-ana-test.wasmer.app/"
        assert "noindex" not in publisher.sites["cv-ana-test"].page

    async def test_only_an_approved_version_can_be_published(self, center, desk):
        with pytest.raises(Refused, match="Approve a version first"):
            await center.publishing.publish(desk, Visibility.PRIVATE, "")

    async def test_a_name_in_use_is_neither_replaced_nor_remembered(
        self, approved, publisher
    ):
        """A remembered link could be withdrawn, which deletes its app."""
        center, desk = approved
        publisher.taken.add("cv-ana-test")
        with pytest.raises(Refused, match="already have an app"):
            await center.publishing.publish(desk, Visibility.PUBLIC, "ana test")
        assert center.board.desk(desk).links == ()

    async def test_the_link_shows_the_approved_words_until_it_is_updated(
        self, approved, publisher
    ):
        center, desk = approved
        await center.publishing.publish(desk, Visibility.PRIVATE, "")
        await center.publishing.close()
        (link,) = center.board.desk(desk).links
        first = publisher.sites[link.app]
        center.board.change(desk, Edit(publications=()), Author.YOU, on=1)
        await center.board.approve(desk, 2)
        assert center.board.desk(desk).links[0].revision == 1
        center.publishing.update(desk, link.app)
        await center.publishing.close()
        (updated,) = center.board.desk(desk).links
        assert (updated.revision, updated.url) == (2, link.url)
        second = publisher.sites[link.app]
        assert "On Tests" in first.page and "On Tests" not in second.page
        assert first.build != second.build

    async def test_a_failed_upload_can_be_tried_again_or_withdrawn(
        self, approved, publisher
    ):
        center, desk = approved
        publisher.fails_with = "no network"
        await center.publishing.publish(desk, Visibility.PRIVATE, "")
        await center.publishing.close()
        (link,) = center.board.desk(desk).links
        assert (link.state, link.trouble) == (LinkState.FAILED, "no network")
        with pytest.raises(Refused, match="still up"):
            await center.publishing.withdraw(desk, link.app)
        publisher.fails_with = None
        center.publishing.update(desk, link.app)
        await center.publishing.close()
        assert center.board.desk(desk).links[0].state is LinkState.LIVE
        await center.publishing.withdraw(desk, link.app)
        assert center.board.desk(desk).links[0].state is LinkState.WITHDRAWN
        assert publisher.sites == {}
        with pytest.raises(Refused, match="no such link"):
            center.publishing.update(desk, link.app)

    async def test_an_upload_cut_by_a_restart_is_not_left_running(self, tmp_path):
        center = control_center(tmp_path)
        desk = center.board.add_offer(OFFER).offer.id
        center.board.save_link(desk, PRIVATE)
        again = control_center(tmp_path)
        assert again.board.desk(desk).links[0].state is LinkState.FAILED


class TestWhoseApp:
    """An app that a link did not make is neither replaced nor deleted."""

    @pytest.fixture
    async def failed(self, approved, publisher):
        """A public link whose upload never went through."""
        center, desk = approved
        publisher.fails_with = "no network"
        await center.publishing.publish(desk, Visibility.PUBLIC, "ana test")
        await center.publishing.close()
        publisher.fails_with = None
        return center, desk

    async def test_a_name_belongs_to_one_link(self, failed):
        center, _ = failed
        other = center.board.add_offer(OFFER).offer.id
        await center.board.approve(other, 1)
        with pytest.raises(Refused, match="already have an app"):
            await center.publishing.publish(other, Visibility.PUBLIC, "ana test")

    async def test_two_offers_that_ask_at_once_do_not_share_it(self, approved):
        center, desk = approved
        other = center.board.add_offer(OFFER).offer.id
        await center.board.approve(other, 1)
        answers = await asyncio.gather(
            *(
                center.publishing.publish(d, Visibility.PUBLIC, "ana test")
                for d in (desk, other)
            ),
            return_exceptions=True,
        )
        assert [type(answer) for answer in answers] == [type(None), Refused]

    async def test_an_app_somebody_made_meanwhile_is_left_alone(
        self, failed, publisher
    ):
        center, desk = failed
        publisher.taken.add("cv-ana-test")
        publisher.sites["cv-ana-test"] = SITE
        with pytest.raises(Refused, match="nothing here shows"):
            await center.publishing.withdraw(desk, "cv-ana-test")
        center.publishing.update(desk, "cv-ana-test")
        await center.publishing.close()
        (link,) = center.board.desk(desk).links
        assert link.state is LinkState.FAILED
        assert publisher.sites == {"cv-ana-test": SITE}

    async def test_a_page_not_seen_yet_is_still_ours(self, approved, publisher):
        center, desk = approved
        publisher.is_slow = True
        await center.publishing.publish(desk, Visibility.PUBLIC, "ana test")
        await center.publishing.close()
        assert center.board.desk(desk).links[0].state is LinkState.FAILED
        publisher.taken.add("cv-ana-test")
        await center.publishing.withdraw(desk, "cv-ana-test")
        assert publisher.sites == {}

    async def test_a_link_being_withdrawn_cannot_be_updated(self, approved, publisher):
        center, desk = approved
        await center.publishing.publish(desk, Visibility.PRIVATE, "")
        await center.publishing.close()
        (link,) = center.board.desk(desk).links
        withdrawing = asyncio.create_task(center.publishing.withdraw(desk, link.app))
        await asyncio.sleep(0)
        with pytest.raises(Refused, match="being changed"):
            center.publishing.update(desk, link.app)
        await withdrawing
        assert center.board.desk(desk).links[0].state is LinkState.WITHDRAWN
        assert publisher.sites == {}


class TestAddresses:
    def test_private_ones_do_not_repeat(self):
        assert len({private_address() for _ in range(50)}) == 50

    def test_a_public_one_can_never_name_the_other_apps(self):
        assert public_address("fps-cv")[0] == "cv-fps-cv"
        assert public_address("fps-cv-mcp")[0] == "cv-fps-cv-mcp"

    @pytest.mark.parametrize("wanted", ["", "x", "--", "ñ", "a" * 60])
    def test_a_name_that_makes_no_address_is_refused(self, wanted):
        with pytest.raises(ValidationError):
            public_address(wanted)


class TestSite:
    def staged(self, tmp_path: Path, link: Link) -> dict:
        write_site(tmp_path, link, SITE, "owner")
        return tomllib.loads((tmp_path / "settings" / "config.toml").read_text())

    def test_the_package_is_private_in_the_registry(self, tmp_path):
        self.staged(tmp_path, PUBLIC)
        package = tomllib.loads((tmp_path / "wasmer.toml").read_text())
        assert package["package"]["private"] is True

    def test_a_private_cv_is_only_at_its_secret_path(self, tmp_path):
        settings = self.staged(tmp_path, PRIVATE)
        assert [p.name for p in (tmp_path / "public").iterdir()] == ["secret"]
        assert (tmp_path / "public/secret/Ana.pdf").read_bytes() == b"%PDF"
        assert settings["general"]["directory-listing"] is False
        (rule,) = settings["advanced"]["headers"]
        assert "noindex" in rule["headers"]["X-Robots-Tag"]

    def test_a_public_page_may_be_listed_and_still_loads_nothing_foreign(
        self, tmp_path
    ):
        (rule,) = self.staged(tmp_path, PUBLIC)["advanced"]["headers"]
        assert "X-Robots-Tag" not in rule["headers"]
        assert "default-src 'none'" in rule["headers"]["Content-Security-Policy"]
        manifest = json.loads((tmp_path / "app.yaml").read_text())
        assert (manifest["name"], manifest["owner"]) == ("cv-ana-test", "owner")


GIVEN_TOKEN = "a-token-of-this-test"
# What `wasmer` 7 says of an app that does not exist.
NO_SUCH_APP = "error: Could not find app 'owner/cv-abc123'"


@pytest.fixture
def wasmer(tmp_path, monkeypatch) -> Path:
    """A stand-in for the program: answers from files, notes how it was called.

    It says whether it got the token of the test and never writes one down: a
    real token in the environment must not reach a file or a failure message.
    """
    folder = tmp_path / "bin"
    folder.mkdir()
    program = folder / "wasmer"
    program.write_text(
        "#!/bin/sh\n"
        f'[ "$WASMER_TOKEN" = "{GIVEN_TOKEN}" ] && signed=yes || signed=no\n'
        f'echo "$* signed=$signed" >> {folder}/calls\n'
        f"cat {folder}/errors >&2 2>/dev/null\n"
        f"exit $(cat {folder}/code 2>/dev/null || echo 0)\n"
    )
    program.chmod(0o755)
    monkeypatch.delenv("WASMER_TOKEN", raising=False)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(links, "SECONDS_BETWEEN_CHECKS", 0)
    return folder


def failing(wasmer: Path, says: str) -> None:
    (wasmer / "errors").write_text(says)
    (wasmer / "code").write_text("1")


def serving(monkeypatch: pytest.MonkeyPatch, page: str) -> list[str]:
    """Let every address answer with *page*; the list fills with those asked."""
    asked: list[str] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        asked.append(str(request.url))
        return httpx2.Response(200, text=page)

    client = httpx2.AsyncClient
    monkeypatch.setattr(
        links.httpx2,
        "AsyncClient",
        lambda **options: client(transport=httpx2.MockTransport(answer), **options),
    )
    return asked


class TestWasmer:
    publisher = WasmerPublisher(owner="owner", token=GIVEN_TOKEN)

    async def test_a_name_is_free_only_when_wasmer_says_so(self, wasmer):
        assert await self.publisher.is_taken("cv-abc123") is True
        failing(wasmer, NO_SUCH_APP)
        assert await self.publisher.is_taken("cv-abc123") is False

    @pytest.mark.parametrize(
        "error",
        [
            "error: not logged in",
            "error: upstream host not found",
            "error: Could not find app 'owner/cv-another'",
        ],
    )
    async def test_no_other_error_passes_for_a_free_name(self, wasmer, error):
        failing(wasmer, error)
        with pytest.raises(PublishingError, match="error: "):
            await self.publisher.is_taken("cv-abc123")
        with pytest.raises(PublishingError, match="error: "):
            await self.publisher.withdraw(PRIVATE)

    async def test_withdrawing_deletes_the_one_app(self, wasmer):
        await self.publisher.withdraw(PRIVATE)
        assert (wasmer / "calls").read_text().splitlines() == [
            "app delete --non-interactive owner/cv-abc123 signed=yes"
        ]

    async def test_withdrawing_what_never_went_up_is_no_failure(self, wasmer):
        failing(wasmer, NO_SUCH_APP)
        await self.publisher.withdraw(PRIVATE)

    async def test_an_error_never_shows_the_token(self, wasmer):
        failing(wasmer, f"bad token {GIVEN_TOKEN} given")
        with pytest.raises(PublishingError) as raised:
            await self.publisher.withdraw(PRIVATE)
        assert str(raised.value) == "bad token … given"

    async def test_a_link_is_live_when_the_world_sees_this_version(
        self, wasmer, monkeypatch
    ):
        asked = serving(monkeypatch, SITE.page)
        await self.publisher.publish(PRIVATE, SITE)
        assert asked == [PRIVATE.url]
        assert "deploy --non-interactive" in (wasmer / "calls").read_text()

    async def test_an_older_page_does_not_pass_for_this_version(
        self, wasmer, monkeypatch
    ):
        serving(monkeypatch, "an older page")
        with pytest.raises(PublishingError, match="does not show it yet"):
            await self.publisher.publish(PRIVATE, SITE)
