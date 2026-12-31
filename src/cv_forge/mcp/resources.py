"""The `fps-cv://` resources: the CV rendered, its data, and how both are made."""

import json

from mcp.server.mcpserver.exceptions import ResourceError

from cv_forge.data.release import ArtifactUnavailable, format_unavailable
from cv_forge.mcp.answers import as_json, link_to, sections_index
from cv_forge.mcp.formats import FORMATS
from cv_forge.mcp.server import get_provider, get_store, mcp
from cv_forge.models.resume import Resume
from cv_forge.models.semantics import SemanticOverlay
from cv_forge.render.renderers import (
    get_section,
    render_html,
    render_latex,
    render_markdown,
    render_typst,
    section_names,
)

# --- The CV rendered ---


@mcp.resource("fps-cv://pdf")
async def cv_pdf() -> bytes:
    """Return the full CV as the original PDF binary.

    Raises `ResourceError` naming the direct download URL when the compiled
    PDF cannot be fetched -- a resource has no `isError` channel, so a
    JSON-RPC error is the only way to carry the reason.
    """
    pdf = await get_provider().fetch_pdf()
    if isinstance(pdf, ArtifactUnavailable):
        raise ResourceError(format_unavailable(pdf))
    return pdf


@mcp.resource("fps-cv://md")
def cv_md() -> str:
    """Return the full CV as markdown."""
    return render_markdown(get_store())


@mcp.resource("fps-cv://md/sections")
def cv_sections_index() -> str:
    """Return available CV section names with approximate line counts."""
    return sections_index()


@mcp.resource("fps-cv://md/sections/{name}")
def cv_section(name: str) -> str:
    """Return a single CV section by name."""
    store = get_store()
    if (section := get_section(store, name)) is not None:
        return section
    available = ", ".join(section_names(store))
    return f"Section '{name}' not found. Available sections: {available}"


@mcp.resource("fps-cv://latex")
def cv_latex() -> str:
    """Return the full CV as LaTeX source (moderncv package)."""
    return render_latex(get_store())


@mcp.resource("fps-cv://html")
def cv_html() -> str:
    """Return the full CV as self-contained interactive HTML."""
    return render_html(get_store())


@mcp.resource("fps-cv://typst")
def cv_typst() -> str:
    """Return the full CV as Typst source (moderner-cv package)."""
    return render_typst(get_store())


# --- Its data ---


@mcp.resource("fps-cv://resume")
def resume_json() -> str:
    """Return the full resume data as JSON."""
    return as_json(get_store().resume)


@mcp.resource("fps-cv://resume/entry/{entry_id}")
def entry_json(entry_id: str) -> str:
    """Return a specific resume entry as JSON."""
    entry = get_store().entry_by_id(entry_id)
    if entry is None:
        return json.dumps({"error": f"Entry '{entry_id}' not found"})
    return as_json(entry)


@mcp.resource("fps-cv://semantics")
def semantics_json() -> str:
    """Return the full semantic overlay data as JSON."""
    return as_json(get_store().semantics)


@mcp.resource("fps-cv://semantics/{entry_id}")
def entry_semantics_json(entry_id: str) -> str:
    """Return semantic annotations for a specific entry as JSON."""
    annotations = get_store().semantics.annotations_for(entry_id)
    if annotations is None:
        return json.dumps({"error": f"No annotations for '{entry_id}'"})
    return as_json(annotations)


@mcp.resource("fps-cv://taxonomy")
def taxonomy_json() -> str:
    """Return the topic taxonomy as JSON."""
    return as_json(get_store().semantics.taxonomy)


@mcp.resource("fps-cv://links/{name}")
def cv_link(name: str) -> str:
    """Return a profile or document link by network name."""
    return link_to(name)


# --- How both are made ---


@mcp.resource("fps-cv://schema/resume")
def resume_schema() -> str:
    """JSON Schema describing the Resume data model (field names, types, constraints)."""
    return json.dumps(Resume.model_json_schema(), indent=2)


@mcp.resource("fps-cv://schema/semantics")
def semantics_schema() -> str:
    """JSON Schema describing the SemanticOverlay data model (annotations, topics, relationships)."""
    return json.dumps(SemanticOverlay.model_json_schema(), indent=2)


@mcp.resource("fps-cv://templates")
def template_catalog() -> str:
    """Lightweight catalog of available output formats and their capabilities."""
    catalog = [
        {"id": format_id, "description": format.description, **format.capabilities}
        for format_id, format in FORMATS.items()
    ]
    return json.dumps(catalog, indent=2)


@mcp.resource("fps-cv://templates/{format_id}")
def template_detail(format_id: str) -> str:
    """Per-format detail: metadata, file roles, and template source code."""
    format = FORMATS.get(format_id)
    if format is None:
        return f"Format '{format_id}' not found. Available: {', '.join(FORMATS)}"
    detail = {
        "id": format_id,
        "description": format.description,
        "capabilities": format.capabilities,
        "files": format.templates(),
    }
    return json.dumps(detail, indent=2)
