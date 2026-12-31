"""Semantic query tools: topic-based lookups, relationships, skill profiles."""

from cv_forge.mcp.server import READ_ONLY_TOOL, get_store, mcp
from cv_forge.models.semantics import EntryAnnotations, TopicTaxonomy


@mcp.tool(
    description="Find resume entries annotated with a topic. Returns entry IDs with labels.",
    annotations=READ_ONLY_TOOL,
)
def query_by_topic(topic: str, include_subtopics: bool = True) -> str:
    store = get_store()
    found = store.entries_by_topic(topic, include_descendants=include_subtopics)
    if not found:
        return f"No entries annotated with topic '{topic}'."
    return "\n".join(
        f"- {entry_id}: {store.entry_label(entry_id)}" for entry_id in found
    )


@mcp.tool(
    description="Get cross-references and relationships for a resume entry.",
    annotations=READ_ONLY_TOOL,
)
def get_relationships(entry_id: str) -> str:
    lines = _relationship_lines(entry_id)
    return "\n".join(lines) or f"No relationships found for '{entry_id}'."


@mcp.tool(
    description="Get skill proficiency levels across the career, optionally filtered by topic.",
    annotations=READ_ONLY_TOOL,
)
def get_skill_profile(topic: str = "") -> str:
    semantics = get_store().semantics
    taxonomy = semantics.taxonomy
    skills = semantics.skill_proficiency
    if topic:
        wanted = set(taxonomy.descendants(topic))
        skills = [skill for skill in skills if skill.topic_id in wanted]
    if not skills:
        return f"No skill proficiency data{f' for topic {topic}' if topic else ''}."
    return "\n".join(
        f"- **{taxonomy.label_of(s.topic_id)}**: {s.level.value} — {s.evidence}"
        for s in skills
    )


@mcp.tool(
    description="Get full semantic context for an entry: topics, relationships, summaries, impact.",
    annotations=READ_ONLY_TOOL,
)
def get_entry_context(entry_id: str) -> str:
    store = get_store()
    if store.entry_by_id(entry_id) is None:
        return f"Entry '{entry_id}' not found."
    notes = store.semantics.annotations_for(entry_id)
    about = {
        **(_annotation_lines(notes, store.semantics.taxonomy) if notes else {}),
        "Relationships": _relationship_lines(entry_id),
    }
    parts = [f"## Context for {entry_id}"]
    for heading, lines in about.items():
        if lines:
            parts += [f"\n### {heading}", *lines]
    return "\n".join(parts)


def _annotation_lines(
    notes: EntryAnnotations, taxonomy: TopicTaxonomy
) -> dict[str, list[str]]:
    return {
        "Topics": [
            f"- {taxonomy.label_of(t.topic_id)}{' (primary)' if t.primary else ''}"
            f" — confidence: {t.confidence}, {t.rationale}"
            for t in notes.topics
        ],
        "Impact": [f"- {i.metric}: {i.value} ({i.scope})" for i in notes.impact],
        "Summaries": [f"- [{s.audience}] {s.summary}" for s in notes.summaries],
    }


def _relationship_lines(entry_id: str) -> list[str]:
    """One line for each relationship, seen from the entry."""
    return [
        f"- → {r.type.value} {r.target_id}: {r.description}"
        if r.source_id == entry_id
        else f"- ← {r.type.value} {r.source_id}: {r.description}"
        for r in get_store().semantics.relationships_for(entry_id)
    ]
