"""The MCP server that the tools and resources register on, and its data.

`mcp` is one for the process. Its data is not: tools and resources take no
argument that could carry a provider, so each asks `get_provider()` for the
one bound around the call. `cv_forge.mcp.app` binds it for every HTTP request
and `cv-forge serve` for a whole stdio session. A module global would let a
second app in the process hand its data to the first app's tools.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from cv_forge.data.provider import CvDataProvider
from cv_forge.data.store import ResumeStore

mcp = MCPServer("cv_francisco_perez_sorrosal")

# Every tool only reads one person's CV.
READ_ONLY_TOOL = ToolAnnotations(
    read_only_hint=True, idempotent_hint=True, open_world_hint=False
)

_active_provider: ContextVar[CvDataProvider] = ContextVar("cv_forge_active_provider")


@contextmanager
def bound_provider(provider: CvDataProvider) -> Iterator[None]:
    """Make `provider` the one tools read from, here and in tasks started here."""
    token = _active_provider.set(provider)
    try:
        yield
    finally:
        _active_provider.reset(token)


def get_provider() -> CvDataProvider:
    try:
        return _active_provider.get()
    except LookupError as exc:
        raise RuntimeError(
            "no CvDataProvider is bound: serve through create_app() or inside "
            "bound_provider(...)"
        ) from exc


def get_store() -> ResumeStore:
    return get_provider().store
