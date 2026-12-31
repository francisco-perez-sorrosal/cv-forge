"""Tests for ResumeStore."""

from __future__ import annotations

import pytest
from loguru import logger

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import EntryId, Institution, Project, WorkEntry
from cv_forge.models.semantics import (
    EntryAnnotations,
    SemanticOverlay,
    Topic,
    TopicAnnotation,
    TopicTaxonomy,
)

# --- Construction and properties ---


class TestConstruction:
    def test_resume_property(self, minimal_store, minimal_resume):
        assert minimal_store.resume is minimal_resume

    def test_semantics_property(self, minimal_store, minimal_semantics):
        assert minimal_store.semantics is minimal_semantics

    def test_entry_index_covers_all_types(self, minimal_store):
        assert minimal_store.entry_by_id("inst-acme") is not None
        assert minimal_store.entry_by_id("work-acme-2023") is not None
        assert minimal_store.entry_by_id("proj-widget") is not None
        assert minimal_store.entry_by_id("pub-nlp-2019") is not None
        assert minimal_store.entry_by_id("patent-widget-2022") is not None
        assert minimal_store.entry_by_id("edu-testuni-phd") is not None
        assert minimal_store.entry_by_id("skill-programming") is not None
        assert minimal_store.entry_by_id("lang-en") is not None
        assert minimal_store.entry_by_id("conf-icml-2019") is not None
        assert minimal_store.entry_by_id("member-asf") is not None


# --- entry_by_id ---


class TestEntryById:
    def test_institution(self, minimal_store):
        entry = minimal_store.entry_by_id("inst-acme")
        assert isinstance(entry, Institution)
        assert entry.name == "Acme Corp"

    def test_work_entry(self, minimal_store):
        entry = minimal_store.entry_by_id("work-acme-2023")
        assert isinstance(entry, WorkEntry)
        assert entry.position == "Senior Engineer"

    def test_nested_project(self, minimal_store):
        entry = minimal_store.entry_by_id("proj-widget")
        assert isinstance(entry, Project)
        assert entry.name == "Widget Builder"

    def test_not_found(self, minimal_store):
        assert minimal_store.entry_by_id("nonexistent") is None


# --- entry_label ---


class TestEntryLabel:
    def test_project_uses_name(self, minimal_store):
        assert minimal_store.entry_label("proj-widget") == "Widget Builder"

    def test_patent_uses_title(self, minimal_store):
        assert (
            minimal_store.entry_label("patent-widget-2022")
            == "Widget Generation Method"
        )

    def test_work_uses_position(self, minimal_store):
        assert minimal_store.entry_label("work-acme-2023") == "Senior Engineer"

    def test_fallback_to_id(self, minimal_store):
        assert minimal_store.entry_label("nonexistent") == "nonexistent"


# --- entries_by_topic ---


class TestEntriesByTopic:
    def test_with_descendants(self, minimal_store):
        found = minimal_store.entries_by_topic("ai")
        assert {"work-acme-2023", "proj-widget"} <= set(found)

    def test_only_the_topic_itself(self, minimal_store):
        found = minimal_store.entries_by_topic("ai.ml", include_descendants=False)
        assert "work-acme-2023" in found
        assert "proj-widget" not in found

    def test_leaves_out_ids_the_resume_does_not_have(self, minimal_resume):
        topic = TopicAnnotation(topic_id="ai", confidence=1.0, provenance="human")
        semantics = SemanticOverlay(
            taxonomy=TopicTaxonomy(topics=[Topic(id="ai", label="AI")]),
            annotations=[
                EntryAnnotations(entry_id=EntryId("gone"), topics=[topic]),
                EntryAnnotations(entry_id=EntryId("proj-widget"), topics=[topic]),
            ],
        )
        store = ResumeStore(minimal_resume, semantics)
        assert store.entries_by_topic("ai") == ["proj-widget"]


# --- References to entries that do not exist ---


@pytest.fixture
def warnings():
    said: list[str] = []
    handler = logger.add(said.append, level="WARNING", format="{message}")
    yield said
    logger.remove(handler)


class TestUnknownEntries:
    def test_sound_data_gives_no_warning(
        self, minimal_resume, minimal_semantics, warnings
    ):
        ResumeStore(minimal_resume, minimal_semantics)
        assert warnings == []

    def test_an_unknown_id_is_named_in_a_warning(self, minimal_resume, warnings):
        unknown = EntryAnnotations(entry_id=EntryId("dangling-id"))
        ResumeStore(minimal_resume, SemanticOverlay(annotations=[unknown]))
        assert "1 unknown entry IDs: ['dangling-id']" in warnings[0]
