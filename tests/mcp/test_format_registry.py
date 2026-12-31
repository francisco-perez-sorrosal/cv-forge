"""The MCP server's list of formats and the templates behind each.

`fps-cv://templates/<format>` hands a client the source of every template
the registry lists for a format, so the list must be the truth: a template
it leaves out is hidden from the client, and one that is gone breaks the read.
"""

from __future__ import annotations

from cv_forge.mcp.resources import _FORMAT_REGISTRY
from cv_forge.render.environment import TEMPLATES_DIR


def registered_templates() -> set[str]:
    return {
        template["name"]
        for format_meta in _FORMAT_REGISTRY.values()
        for template in format_meta["files"]
    }


def test_every_registered_template_exists():
    on_disk = {path.name for path in TEMPLATES_DIR.iterdir()}
    assert registered_templates() - on_disk == set()


def test_every_template_belongs_to_a_format():
    on_disk = {path.name for path in TEMPLATES_DIR.glob("*.j2")}
    assert on_disk - registered_templates() == set()


def test_each_format_has_one_main_template():
    mains = {
        format_id: [t["name"] for t in meta["files"] if t["role"] == "main"]
        for format_id, meta in _FORMAT_REGISTRY.items()
    }
    assert [format_id for format_id, main in mains.items() if len(main) != 1] == []
