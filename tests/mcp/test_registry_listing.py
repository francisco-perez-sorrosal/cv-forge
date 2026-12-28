"""The MCP registry listing leads to the live server and holds no copy of the CV."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[2]
LISTING = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
DESCRIPTION_LIMIT = 100


def test_listing_points_to_the_deployed_server_and_ships_no_package():
    plugin = json.loads(
        (ROOT / "plugins/cv/.claude-plugin/plugin.json").read_text(encoding="utf-8")
    )
    (server,) = plugin["mcpServers"].values()
    assert [remote["url"] for remote in LISTING["remotes"]] == [server["url"]]
    assert "packages" not in LISTING


def test_listing_names_the_pdf_of_the_latest_release():
    published = LISTING["_meta"]["io.modelcontextprotocol.registry/publisher-provided"]
    assert "/releases/latest/download/" in published["latestPdf"]


def test_listing_carries_the_version_of_the_project():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert LISTING["version"] == project["project"]["version"]


def test_description_fits_the_registry():
    assert len(LISTING["description"]) <= DESCRIPTION_LIMIT
