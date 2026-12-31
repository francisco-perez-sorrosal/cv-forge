"""Semantic overlay models for CV annotation, classification, and querying.

The semantic overlay lives in a separate file from the resume data, enabling
clean separation of facts (human-authored) from annotations (LLM-refinable).
All annotations reference resume entries by their stable IDs.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field

from cv_forge.models.base import CvModel, EntryId

# --- Enums ---


class Provenance(StrEnum):
    """Who authored this annotation."""

    human = "human"
    llm = "llm"
    derived = "derived"  # Computed from other annotations


class RelationshipType(StrEnum):
    """Types of cross-entry relationships."""

    relates_to = "relates-to"
    derived_from = "derived-from"
    resulted_in = "resulted-in"
    uses_skill = "uses-skill"
    published_as = "published-as"  # work project -> publication
    patented_as = "patented-as"  # work project -> patent
    presented_at = "presented-at"  # work/publication -> conference
    supervised_by = "supervised-by"  # project -> education/research
    continuation_of = "continuation-of"  # project -> earlier project


class ProficiencyLevel(StrEnum):
    """Skill proficiency on a standardized scale."""

    novice = "novice"
    beginner = "beginner"
    intermediate = "intermediate"
    advanced = "advanced"
    expert = "expert"
    thought_leader = "thought-leader"


class RelevanceLevel(StrEnum):
    """How relevant an entry is for a given audience."""

    primary = "primary"  # Must include
    secondary = "secondary"  # Include if space allows
    tertiary = "tertiary"  # Omit unless specifically asked
    exclude = "exclude"  # Never include for this audience


# --- Topic Taxonomy ---


class Topic(CvModel):
    """A topic in the hierarchical taxonomy.

    Topics form a tree via dot-separated IDs:
    'ai.ml.nlp.entity-matching'

    The ID encodes the hierarchy — 'ai.ml' is the parent of 'ai.ml.nlp'.
    """

    id: str = Field(
        description="Dot-separated hierarchical path (e.g., 'ai.ml.nlp'). "
        "This IS the topic identity."
    )
    label: str = Field(description="Human-readable display name")
    description: str = ""
    aliases: list[str] = Field(
        [],
        description="Alternative names (e.g., ['NLP', 'natural language processing'])",
    )


class TopicTaxonomy(CvModel):
    """The full topic taxonomy. Defined once, referenced by annotations."""

    version: str = "1.0.0"
    topics: list[Topic] = []

    def topic_by_id(self, topic_id: str) -> Topic | None:
        return next((topic for topic in self.topics if topic.id == topic_id), None)

    def label_of(self, topic_id: str) -> str:
        """What a person calls the topic, or its id when it is not declared."""
        topic = self.topic_by_id(topic_id)
        return topic.label if topic else topic_id

    def descendants(self, topic_id: str) -> list[str]:
        """Return all topic IDs that are descendants of (or equal to) the given ID."""
        return [t.id for t in self.topics if t.id.startswith(topic_id)]


# --- Per-entry annotations ---


class TopicAnnotation(CvModel):
    """A topic assigned to a resume entry."""

    topic_id: str = Field(alias="topicId", description="Reference to taxonomy topic ID")
    confidence: float = Field(ge=0.0, le=1.0, description="Classification certainty")
    provenance: Provenance
    rationale: str = Field("", description="Why this topic was assigned")
    primary: bool = Field(
        False, description="Primary topic for the entry (vs supporting)"
    )


class TemporalRelevance(CvModel):
    """How a topic's relevance to the candidate changes over time."""

    topic_id: str = Field(alias="topicId")
    period: str = Field(description="Date range (e.g., '2010-2015', '2020-present')")
    weight: float = Field(
        ge=0.0,
        le=1.0,
        description="Relevance weight during this period (1.0 = primary focus)",
    )
    note: str = ""


class SkillProficiency(CvModel):
    """Track skill proficiency at a specific entry/time."""

    topic_id: str = Field(alias="topicId", description="Skill as topic ID")
    level: ProficiencyLevel
    entry_id: EntryId = Field(
        "",
        alias="entryId",
        description="Resume entry where this was demonstrated. Empty = overall/current level.",
    )
    evidence: str = Field("", description="What demonstrates this proficiency level")
    provenance: Provenance = Provenance.human


class Relationship(CvModel):
    """A directed relationship between two resume entries."""

    source_id: EntryId = Field(alias="sourceId", description="From entry ID")
    target_id: EntryId = Field(alias="targetId", description="To entry ID")
    type: RelationshipType
    description: str = ""
    provenance: Provenance = Provenance.human
    confidence: float = Field(1.0, ge=0.0, le=1.0)


class _AboutAnEntry(CvModel):
    entry_id: EntryId = Field(alias="entryId")


class ImpactIndicator(_AboutAnEntry):
    """Quantifiable impact beyond citations."""

    metric: str = Field(
        description="What is measured (e.g., 'team_size', 'users_served')"
    )
    value: str = Field(description="The value (string to allow '50+', '$2M', etc.)")
    scope: str = Field(
        "", description="Context (e.g., 'organization-wide', 'team-level')"
    )
    provenance: Provenance = Provenance.human


class AudienceRelevance(_AboutAnEntry):
    """How relevant an entry is for a specific audience type."""

    audience: str = Field(
        description="Audience type (e.g., 'hiring-manager', 'academic-committee', "
        "'executive', 'startup-founder', 'peer-researcher')"
    )
    relevance: RelevanceLevel
    reason: str = ""
    provenance: Provenance = Provenance.human


class EntrySummary(_AboutAnEntry):
    """One-line summary of a resume entry, optionally audience-specific."""

    summary: str
    audience: str = Field("general", description="Which audience this summary targets")
    provenance: Provenance
    model: str = Field("", description="LLM model that generated this (empty if human)")


# --- Aggregated per-entry container ---


class EntryAnnotations(_AboutAnEntry):
    """All annotations for a single resume entry, keyed by entry ID."""

    topics: list[TopicAnnotation] = []
    summaries: list[EntrySummary] = []
    audience_relevance: list[AudienceRelevance] = Field([], alias="audienceRelevance")
    impact: list[ImpactIndicator] = []


# --- Top-level Semantic Overlay ---


class SemanticOverlay(CvModel):
    """Semantic annotations for all resume entries.

    References entries in resume.yaml by their stable IDs.
    Designed to be sparse — entries without annotations are simply absent.
    LLMs populate this over time; humans can also edit directly.
    """

    version: str = "1.0.0"
    taxonomy: TopicTaxonomy = TopicTaxonomy()
    annotations: list[EntryAnnotations] = []
    relationships: list[Relationship] = []
    temporal_relevance: list[TemporalRelevance] = Field([], alias="temporalRelevance")
    skill_proficiency: list[SkillProficiency] = Field([], alias="skillProficiency")

    def annotations_for(self, entry_id: str) -> EntryAnnotations | None:
        return next((a for a in self.annotations if a.entry_id == entry_id), None)

    def relationships_for(self, entry_id: str) -> list[Relationship]:
        return [r for r in self.relationships if entry_id in (r.source_id, r.target_id)]

    def entries_by_topic(
        self, topic_id: str, include_descendants: bool = True
    ) -> list[str]:
        """Return entry IDs annotated with this topic (or its descendants)."""
        match_ids = (
            set(self.taxonomy.descendants(topic_id))
            if include_descendants
            else {topic_id}
        )
        return [
            ann.entry_id
            for ann in self.annotations
            if any(ta.topic_id in match_ids for ta in ann.topics)
        ]

    def all_referenced_ids(self) -> set[EntryId]:
        """Collect all entry IDs referenced anywhere in the overlay."""
        return {
            note.entry_id
            for ann in self.annotations
            for note in (ann, *ann.summaries, *ann.audience_relevance, *ann.impact)
        }.union(
            (skill.entry_id for skill in self.skill_proficiency if skill.entry_id),
            (relation.source_id for relation in self.relationships),
            (relation.target_id for relation in self.relationships),
        )

    def all_referenced_topic_ids(self) -> set[str]:
        """Collect all topic IDs the overlay uses, declared or not."""
        return {
            *(topic.topic_id for ann in self.annotations for topic in ann.topics),
            *(period.topic_id for period in self.temporal_relevance),
            *(skill.topic_id for skill in self.skill_proficiency),
        }
