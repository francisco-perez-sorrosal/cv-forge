"""`CvDataProvider`: what it serves while releases come, fail and change."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path

import anyio
import pytest
import yaml

from cv_forge.data.provider import (
    CvDataProvider,
    Failed,
    Fresh,
    Pinned,
    Stale,
    Unchanged,
    Updated,
)
from cv_forge.data.snapshot import (
    BakedSnapshot,
    CvDataSnapshot,
    LocalDir,
    ReleaseAssets,
)
from tests.support.releases import ScriptedReleases, manifest, unavailable

RESUME = yaml.dump({"personal_info": {"name": "Provider Test"}}).encode()
SEMANTICS = yaml.dump({"version": "1.0.0"}).encode()
ASSETS = {"resume.yaml": RESUME, "resume-semantics.yaml": SEMANTICS}
OLD, NEW = "2026.09.01", "2026.09.13"


def snapshot(origin: LocalDir | ReleaseAssets | BakedSnapshot) -> CvDataSnapshot:
    return CvDataSnapshot.parse(RESUME, SEMANTICS, origin)


@pytest.fixture
def released() -> CvDataSnapshot:
    return snapshot(ReleaseAssets(tag=OLD, published_at=datetime.now(UTC)))


@pytest.fixture
def baked() -> CvDataSnapshot:
    """What the deploy put in the image: the release that was the latest then."""
    return snapshot(BakedSnapshot(staged_at=datetime.now(UTC), tag=OLD))


def refresh(provider: CvDataProvider):
    return asyncio.run(provider.refresh_once())


class TestBeforeTheFirstRefresh:
    def test_a_provider_without_releases_is_pinned(self):
        local = snapshot(LocalDir(Path("/data")))
        provider = CvDataProvider(initial=local, fetcher=None)
        assert provider.state == Pinned()
        assert provider.current_tag is None

    def test_a_pinned_provider_has_no_refresh_loop(self, released):
        provider = CvDataProvider(initial=released, fetcher=None)

        async def run():
            await asyncio.wait_for(provider.run_refresh_loop(anyio.Event()), 0.5)

        asyncio.run(run())  # raises TimeoutError if the loop goes on

    def test_data_of_a_release_is_fresh(self, released):
        provider = CvDataProvider(released, ScriptedReleases(manifest(OLD)))
        assert isinstance(provider.state, Fresh)

    def test_baked_data_does_not_claim_to_have_been_checked(self, baked):
        provider = CvDataProvider(baked, ScriptedReleases(manifest(OLD)))
        assert provider.state == Stale(
            last_success_at=None,
            last_error="no refresh attempted yet",
            consecutive_failures=0,
        )


class TestANewRelease:
    def test_takes_the_place_of_the_data_and_the_store(self, released):
        releases = ScriptedReleases(manifest(NEW, ASSETS), ASSETS)
        provider = CvDataProvider(released, releases)
        old_store = provider.store

        assert refresh(provider) == Updated(NEW)
        assert provider.current_tag == NEW
        assert isinstance(provider.snapshot.origin, ReleaseAssets)
        assert sorted(releases.fetched) == sorted(ASSETS)
        assert isinstance(provider.state, Fresh)
        assert provider.store is not old_store
        assert provider.store.resume is provider.snapshot.resume

    def test_may_have_no_semantics(self, released):
        only_resume = {"resume.yaml": RESUME}
        releases = ScriptedReleases(manifest(NEW, only_resume), only_resume)

        assert refresh(CvDataProvider(released, releases)) == Updated(NEW)
        assert releases.fetched == ["resume.yaml"]

    def test_the_same_release_is_not_fetched_again(self, released):
        releases = ScriptedReleases(manifest(OLD, ASSETS), ASSETS)
        provider = CvDataProvider(released, releases)

        assert refresh(provider) == Unchanged(OLD)
        assert refresh(provider) == Unchanged(OLD)
        assert releases.fetched == []
        assert isinstance(provider.state, Fresh)

    def test_baked_data_is_replaced_once_by_the_release_it_was_baked_from(self, baked):
        releases = ScriptedReleases(manifest(OLD, ASSETS), ASSETS)
        provider = CvDataProvider(baked, releases)

        assert refresh(provider) == Updated(OLD)
        assert isinstance(provider.snapshot.origin, ReleaseAssets)
        assert refresh(provider) == Unchanged(OLD)
        assert releases.fetched == list(ASSETS)


BROKEN = b"{unterminated: [1,2"


class TestAFailedRefresh:
    @pytest.mark.parametrize(
        ("releases", "reason"),
        [
            pytest.param(
                ScriptedReleases(unavailable(reason="timeout")), "timeout", id="offline"
            ),
            pytest.param(
                ScriptedReleases(
                    manifest(NEW, ASSETS | {"resume.yaml": BROKEN}),
                    ASSETS | {"resume.yaml": BROKEN},
                ),
                "parsing",
                id="malformed data",
            ),
            pytest.param(
                ScriptedReleases(
                    manifest(NEW, ASSETS), ASSETS | {"resume.yaml": RESUME + b" "}
                ),
                "too_large",
                id="larger than it says",
            ),
            pytest.param(
                ScriptedReleases(
                    manifest(NEW, ASSETS),
                    ASSETS | {"resume.yaml": RESUME.replace(b"Test", b"Best")},
                ),
                "checksum_mismatch",
                id="other bytes than it says",
            ),
            pytest.param(
                ScriptedReleases(
                    manifest(NEW, ASSETS),
                    ASSETS
                    | {"resume-semantics.yaml": unavailable("resume-semantics.yaml")},
                ),
                "resume-semantics.yaml: http_error",
                id="an asset is gone",
            ),
            pytest.param(
                ScriptedReleases(manifest(NEW)), "resume.yaml: missing", id="no resume"
            ),
            pytest.param(
                ScriptedReleases(manifest(NEW, ASSETS)), "resume.yaml", id="a bug"
            ),
        ],
    )
    def test_leaves_the_data_as_it_was_and_says_why(self, released, releases, reason):
        provider = CvDataProvider(released, releases)

        outcome = refresh(provider)

        assert isinstance(outcome, Failed)
        assert reason in outcome.reason
        assert provider.snapshot is released
        assert provider.current_tag == OLD
        assert isinstance(provider.state, Stale)
        assert provider.state.last_error == outcome.reason
        assert provider.state.last_success_at is not None

    def test_failures_in_a_row_are_counted(self, released):
        provider = CvDataProvider(released, ScriptedReleases(unavailable()))
        refresh(provider)
        refresh(provider)
        assert provider.state.consecutive_failures == 2
