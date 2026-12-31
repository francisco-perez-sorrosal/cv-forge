"""What a tool and a resource both answer, worded once."""

from __future__ import annotations

import json

from pydantic import BaseModel

from cv_forge.mcp.server import get_store
from cv_forge.render.renderers import render_sections


def as_json(model: BaseModel) -> str:
    return json.dumps(model.model_dump(by_alias=True), indent=2, default=str)


def sections_index() -> str:
    """The sections the CV has, with how long each one is."""
    return "\n".join(
        f"- {name} (~{text.count('\n') + 1} lines)"
        for name, text in render_sections(get_store()).items()
    )


def link_to(name: str) -> str:
    """The address of a profile or document, or the names there are."""
    info = get_store().resume.personal_info
    available = ", ".join(profile.network for profile in info.profiles)
    return info.address_of(name) or f"Link '{name}' not found. Available: {available}"
