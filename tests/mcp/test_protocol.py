"""What a client sees through the MCP protocol: its tools, and the PDF."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
import yaml
from mcp.shared.exceptions import MCPError

from cv_forge.data.provider import CvDataProvider
from cv_forge.data.release import PDF_ASSET_NAME
from cv_forge.data.snapshot import BakedSnapshot, CvDataSnapshot, ReleaseAssets
from cv_forge.mcp.app import create_app
from tests.support.mcp_client import http_client, mcp_session
from tests.support.releases import ScriptedReleases, manifest, unavailable

RESUME = yaml.dump({"personal_info": {"name": "Protocol Test"}}).encode()
TAG = "2026.09.13"
NO_PDF = unavailable(PDF_ASSET_NAME, reason="no_release")


@pytest.fixture
def without_pdf() -> CvDataProvider:
    """Serves a release whose PDF cannot be fetched."""
    origin = ReleaseAssets(tag=TAG, published_at=datetime.now(UTC))
    return CvDataProvider(
        initial=CvDataSnapshot.parse(RESUME, None, origin),
        fetcher=ScriptedReleases(manifest(TAG), {PDF_ASSET_NAME: NO_PDF}),
    )


def in_session(provider: CvDataProvider, ask):
    async def run():
        async with (
            http_client(create_app(provider)) as client,
            mcp_session(client) as session,
        ):
            return await ask(session)

    return asyncio.run(run())


def test_every_tool_says_that_it_only_reads(without_pdf):
    listed = in_session(without_pdf, lambda session: session.list_tools())

    assert len(listed.tools) == 16
    hints = {
        (
            tool.annotations.read_only_hint,
            tool.annotations.idempotent_hint,
            tool.annotations.open_world_hint,
        )
        for tool in listed.tools
    }
    assert hints == {(True, True, False)}


def test_a_request_needs_no_session(without_pdf):
    """Wasmer Edge may send each request to another instance."""

    async def ask():
        async with http_client(create_app(without_pdf)) as client:
            return await client.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                headers={"Accept": "application/json, text/event-stream"},
            )

    assert asyncio.run(ask()).status_code == 200


def test_the_tool_says_why_there_is_no_pdf_and_what_to_do_instead(without_pdf):
    result = in_session(
        without_pdf, lambda session: session.call_tool("get_cv", {"format": "pdf"})
    )

    assert result.is_error is True
    said = result.content[0].text
    assert "artifact_unavailable" in said
    assert "no_release" in said
    assert NO_PDF.download_url in said
    assert "get_cv_pdf_link" in said


def test_the_resource_says_where_to_download_the_pdf(without_pdf):
    async def read(session) -> str:
        # Caught here: on its way out of the session it would be wrapped in
        # an exception group.
        with pytest.raises(MCPError) as refused:
            await session.read_resource("fps-cv://pdf")
        return refused.value.error.message

    assert NO_PDF.download_url in in_session(without_pdf, read)


def test_the_pdf_is_fetched_once_even_before_the_first_refresh():
    releases = ScriptedReleases(
        unavailable(reason="no_release"), {PDF_ASSET_NAME: b"%PDF-1.4 fake"}
    )
    baked = BakedSnapshot(staged_at=datetime.now(UTC), tag=None)
    provider = CvDataProvider(
        initial=CvDataSnapshot.parse(RESUME, None, baked), fetcher=releases
    )

    async def ask_twice(session):
        await session.call_tool("get_cv", {"format": "pdf"})
        return await session.call_tool("get_cv", {"format": "pdf"})

    assert in_session(provider, ask_twice).is_error is not True
    assert releases.fetched == [PDF_ASSET_NAME]
