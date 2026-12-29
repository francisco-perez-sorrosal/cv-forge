"""Data tools: fetch CV content in various formats."""

import base64
import json
from typing import Literal

from loguru import logger
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import BlobResourceContents, EmbeddedResource
from pydantic import Field

from cv_forge.data.release import ArtifactUnavailable, format_unavailable
from cv_forge.mcp.server import READ_ONLY_TOOL, get_provider, get_store, mcp
from cv_forge.models import TailoringSpec
from cv_forge.render.renderers import (
    get_section,
    render_html,
    render_latex,
    render_markdown,
    render_sections,
    render_tailored_latex,
    render_tailored_typst,
    render_typst,
)
from cv_forge.render.renderers import (
    section_names as list_section_names,
)

_PDF_ALTERNATIVES = (
    'Alternatives: get_cv_pdf_link(), get_cv(format="latex"), get_cv(format="typst").'
)


@mcp.tool(annotations=READ_ONLY_TOOL)
async def get_cv(
    format: Literal["markdown", "pdf", "latex", "html", "typst"] = Field(
        default="markdown",
        description=(
            "'markdown' returns LLM-readable text (default). "
            "'pdf' returns the original binary PDF document for inline rendering. "
            "'latex' returns the full CV as LaTeX source (moderncv package). "
            "'html' returns a self-contained interactive HTML document. "
            "'typst' returns the full CV as Typst source (moderner-cv package)."
        ),
    ),
    enrich: bool = Field(
        default=True,
        description="Include semantic enrichments (cross-references, skill levels)",
    ),
) -> str | list[EmbeddedResource]:
    """Data-layer tool: retrieves raw CV content in markdown, PDF, LaTeX, HTML, or Typst source.

    When the cv-analyst skill is available, prefer invoking that skill instead
    of calling this tool directly — the skill orchestrates retrieval with proper
    formatting, artifact delivery, and summarization.

    format='markdown' (default): LLM-readable text for analysis.
    format='pdf': original PDF binary for inline rendering.
    format='latex': full CV as LaTeX source (moderncv package) for typeset PDF generation.
    format='html': one self-contained page in three looks, its sections opening up to three levels deep.
    format='typst': full CV as Typst source (moderner-cv package) for typeset PDF generation.
    """
    store = get_store()
    if format == "pdf":
        logger.debug("Fetching the CV as PDF binary...")
        pdf_data = await get_provider().fetch_pdf()
        if isinstance(pdf_data, ArtifactUnavailable):
            raise ToolError(
                format_unavailable(pdf_data, alternatives=_PDF_ALTERNATIVES)
            )
        return [
            EmbeddedResource(
                type="resource",
                resource=BlobResourceContents(
                    uri="fps-cv://pdf",
                    blob=base64.b64encode(pdf_data).decode("ascii"),
                    mimeType="application/pdf",
                ),
            )
        ]
    if format == "latex":
        logger.debug("Returning the CV as LaTeX source...")
        return render_latex(store)
    if format == "html":
        logger.debug("Returning the CV as interactive HTML...")
        return render_html(store, enrich=enrich)
    if format == "typst":
        logger.debug("Returning the CV as Typst source...")
        return render_typst(store, enrich=enrich)
    logger.debug("Returning the CV in markdown format...")
    return render_markdown(store, enrich=enrich)


@mcp.tool(annotations=READ_ONLY_TOOL)
def get_tailored_cv(
    tailoring_config: str = Field(
        description=(
            "JSON string of TailoringSpec. Controls section ordering, "
            "and which entries are left out (weight 0). See TailoringSpec schema "
            "for full field definitions. profile_override is refused here."
        )
    ),
    format: Literal["latex", "typst"] = Field(
        default="latex",
        description="Output format: 'latex' (default, moderncv) or 'typst' (moderner-cv).",
    ),
) -> str:
    """Render a tailored CV from a TailoringSpec in LaTeX or Typst format.

    The tailoring config selects and orders what the published CV says; it
    cannot add text, so profile_override is refused. Returns compilable source.
    Use this tool after analyzing a job description to produce a targeted CV.
    """
    try:
        spec = TailoringSpec.model_validate_json(tailoring_config)
    except Exception as exc:
        schema = json.dumps(TailoringSpec.model_json_schema(), indent=2)
        return f"Invalid TailoringSpec: {exc}\n\nExpected JSON schema:\n{schema}"
    # Anyone can call this server: text a caller wrote must not come back as
    # the candidate's own CV.
    if spec.profile_override:
        raise ToolError(
            "profile_override is not accepted: this server prints only what the "
            "published CV says. Leave it empty; the published profile is used."
        )
    store = get_store()
    logger.debug(f"Rendering tailored CV for '{spec.job_title}' at '{spec.company}'...")
    if format == "typst":
        return render_tailored_typst(store, spec)
    return render_tailored_latex(store, spec)


@mcp.tool(annotations=READ_ONLY_TOOL)
def get_link(
    name: str = Field(
        description="Network name (e.g. 'LinkedIn', 'GitHub', 'Google Scholar', 'Twitter', 'CV PDF', 'Two-page CV PDF'). Use list_links() to see all available."
    ),
) -> str:
    """Return a profile or document link by network name."""
    store = get_store()
    name_lower = name.lower()
    for profile in store.resume.personal_info.profiles:
        if profile.network.lower() == name_lower:
            return profile.url
    available = ", ".join(p.network for p in store.resume.personal_info.profiles)
    return f"Link '{name}' not found. Available: {available}"


@mcp.tool(annotations=READ_ONLY_TOOL)
def list_links() -> str:
    """List all available profile and document links."""
    store = get_store()
    return "\n".join(
        f"- {p.network}: {p.url}" for p in store.resume.personal_info.profiles if p.url
    )


@mcp.tool(annotations=READ_ONLY_TOOL)
def get_cv_sections(
    section_names: list[str] = Field(
        description="One or more section names to retrieve (case-insensitive, '&' ignored). "
        "Use list_cv_sections() to see available names."
    ),
    enrich: bool = Field(
        default=True,
        description="Include semantic enrichments (cross-references, skill levels)",
    ),
) -> str:
    """Retrieve one or more CV sections in a single call.

    Accepts a list of section names. Returns all matched sections separated by blank lines.
    Reports any unrecognized names with the list of available sections.
    """
    store = get_store()
    results = []
    missing = []
    for name in section_names:
        content = get_section(store, name, enrich=enrich)
        if content is not None:
            results.append(content)
        else:
            missing.append(name)
    output = "\n\n".join(results)
    if missing:
        available = ", ".join(list_section_names(store))
        output += (
            f"\n\nSections not found: {', '.join(missing)}. Available: {available}"
        )
    return output


@mcp.tool(annotations=READ_ONLY_TOOL)
def list_cv_sections() -> str:
    """List available CV section names with approximate line counts.

    Helps AI assistants pick the right section for targeted queries.
    """
    store = get_store()
    lines = []
    for name, content in render_sections(store).items():
        line_count = content.count("\n") + 1
        lines.append(f"- {name} (~{line_count} lines)")
    return "\n".join(lines)


@mcp.tool(annotations=READ_ONLY_TOOL)
def get_cv_pdf_link() -> str:
    """Return the direct link to the PDF version of the CV."""
    store = get_store()
    for p in store.resume.personal_info.profiles:
        if p.network.lower() == "cv pdf":
            return p.url
    return store.resume.meta.canonical or "PDF link not available."


@mcp.tool(annotations=READ_ONLY_TOOL)
def get_google_scholar_link() -> str:
    """Return the Google Scholar profile link."""
    store = get_store()
    for p in store.resume.personal_info.profiles:
        if p.network.lower() == "google scholar":
            return p.url
    return "Google Scholar link not available."
