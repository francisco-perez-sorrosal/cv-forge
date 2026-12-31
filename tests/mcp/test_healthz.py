"""`GET /healthz`: what is served, where it came from and how fresh it is."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from cv_forge import __version__
from cv_forge.data.provider import CvDataProvider
from cv_forge.data.snapshot import CvDataSnapshot, LocalDir, ReleaseAssets
from cv_forge.mcp.app import create_app
from tests.support.mcp_client import http_client, mcp_session
from tests.support.releases import ScriptedReleases, manifest, unavailable

TAG = "2026.09.13"


def snapshot(origin: LocalDir | ReleaseAssets, name: str = "Test") -> CvDataSnapshot:
    resume = yaml.dump({"personal_info": {"name": name}}).encode()
    return CvDataSnapshot.parse(resume, None, origin)


def pinned(path: str = "/data", name: str = "Test") -> CvDataProvider:
    return CvDataProvider(initial=snapshot(LocalDir(Path(path)), name), fetcher=None)


def refreshed(releases: ScriptedReleases) -> CvDataProvider:
    """A provider that served TAG and has just looked for a newer release."""
    origin = ReleaseAssets(tag=TAG, published_at=datetime.now(UTC))
    provider = CvDataProvider(initial=snapshot(origin), fetcher=releases)
    asyncio.run(provider.refresh_once())
    return provider


def healthz(provider: CvDataProvider, **headers: str):
    async def ask():
        async with http_client(create_app(provider)) as client:
            return await client.get("/healthz", headers=headers)

    return asyncio.run(ask())


def test_fresh_data_reports_no_failures_and_no_error():
    response = healthz(refreshed(ScriptedReleases(manifest(TAG))))

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["refresh_state"] == "fresh"
    assert body["consecutive_failures"] == 0
    assert body["last_success_at"]
    assert "last_error" not in body
    assert body["release_tag"] == TAG
    assert body["origin"]["kind"] == "release"
    assert body["cv_forge_version"] == __version__


def test_a_failed_refresh_still_answers_200_and_says_why():
    response = healthz(
        refreshed(ScriptedReleases(unavailable(reason="timeout"))),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["refresh_state"] == "stale"
    assert body["consecutive_failures"] > 0
    assert "timeout" in body["last_error"]


def test_data_from_a_directory_is_pinned_and_has_no_failures_to_report():
    body = healthz(pinned("/data")).json()

    assert body["refresh_state"] == "pinned"
    assert body["origin"] == {"kind": "local_dir", "path": "/data"}
    assert "last_error" not in body
    assert "consecutive_failures" not in body


def test_a_page_on_localhost_may_ask():
    assert healthz(pinned(), Origin="http://localhost:3000").status_code == 200


def test_there_is_no_app_without_data():
    with pytest.raises(TypeError):
        create_app()


def test_two_apps_in_one_process_each_serve_their_own_data():
    first = create_app(pinned("/data/one", "Provider One"))
    second = pinned("/data/two", "Provider Two")
    assert create_app(second).state.provider is second

    async def ask_the_first():
        async with http_client(first) as client:
            health = (await client.get("/healthz")).json()
            async with mcp_session(client) as session:
                cv = await session.call_tool("get_cv", {"format": "markdown"})
            return health, cv.content[0].text

    health, markdown = asyncio.run(ask_the_first())
    assert health["origin"]["path"] == "/data/one"
    assert "Provider One" in markdown
    assert "Provider Two" not in markdown
