"""Structured query tools: filter and retrieve resume entries."""

from pydantic import Field

from cv_forge.data.store import ResumeStore
from cv_forge.mcp.answers import as_json
from cv_forge.mcp.server import READ_ONLY_TOOL, get_store, mcp
from cv_forge.models.resume import Resume, WorkEntry
from cv_forge.render.renderers import render_work_entry


@mcp.tool(
    description="Filter work entries by company, date range, or topic. Returns matching entries as markdown.",
    annotations=READ_ONLY_TOOL,
)
def query_work(
    company: str = "",
    start_year: str = "",
    end_year: str = "",
    topic: str = "",
    enrich: bool = Field(
        default=True,
        description="Include semantic enrichments (cross-references to publications/patents)",
    ),
) -> str:
    store = get_store()
    work = store.resume.work
    if company:
        work = [w for w in work if _is_at(company, w, store.resume)]
    if start_year and end_year:
        work = [w for w in work if _overlaps(w, start_year, end_year)]
    if topic:
        on_topic = set(store.entries_by_topic(topic))
        work = [w for w in work if on_topic & {w.id, *(p.id for p in w.projects)}]
    if not work:
        return "No matching work entries found."
    return "\n\n".join(render_work_entry(w, store, enrich=enrich) for w in work)


def _is_at(company: str, role: WorkEntry, resume: Resume) -> bool:
    """Whether *company* is part of a name the employer has or had."""
    employer = resume.institution_by_id(role.institution_id)
    names = (employer.name, *employer.aliases) if employer else ()
    return any(company.lower() in name.lower() for name in names)


def _overlaps(role: WorkEntry, start: str, end: str) -> bool:
    return role.start_date <= end and (not role.end_date or role.end_date >= start)


@mcp.tool(
    description="Retrieve a specific resume entry by its stable ID. Returns JSON representation.",
    annotations=READ_ONLY_TOOL,
)
def get_entry(entry_id: str) -> str:
    entry = get_store().entry_by_id(entry_id)
    return as_json(entry) if entry else f"Entry '{entry_id}' not found."


@mcp.tool(
    description="List all entry IDs with labels, optionally filtered by section type (work, patents, publications, education, certificates, conferences, memberships, skills, book_reviews).",
    annotations=READ_ONLY_TOOL,
)
def list_entry_ids(section: str = "") -> str:
    sections = _labels_by_section(get_store())
    if section:
        wanted = section.lower()
        if wanted not in sections:
            return f"Unknown section '{section}'. Available: {', '.join(sections)}"
        return "\n".join(_entry_lines(sections[wanted])) or "No entries found."
    lines = []
    for name, labels in sections.items():
        if labels:
            lines += [f"\n## {name}", *_entry_lines(labels)]
    return "\n".join(lines) or "No entries found."


type _Labels = list[tuple[str, str]]


def _entry_lines(labels: _Labels) -> list[str]:
    return [f"- {entry_id}: {label}" for entry_id, label in labels]


def _labels_by_section(store: ResumeStore) -> dict[str, _Labels]:
    """Section -> the id of each of its entries, and what to call it."""
    r = store.resume
    at = store.resume.institution_name
    return {
        "work": [
            *((w.id, f"{w.position} at {at(w.institution_id)}") for w in r.work),
            *((p.id, f"  Project: {p.name}") for w in r.work for p in w.projects),
        ],
        "institutions": [(i.id, f"{i.name} ({i.type.value})") for i in r.institutions],
        "patents": [(p.id, p.title) for p in r.patents],
        "publications": [(p.id, p.name) for p in r.publications],
        "education": [
            (e.id, f"{e.study_type} at {at(e.institution_id)}") for e in r.education
        ],
        "certificates": [(c.id, c.name) for c in r.certificates],
        "conferences": [(c.id, c.name) for c in r.conferences],
        "memberships": [(m.id, m.organization) for m in r.memberships],
        "skills": [(s.id, s.name) for s in r.skills],
        "book_reviews": [(b.id, b.title) for b in r.book_reviews],
    }
