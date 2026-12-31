"""ResumeStore: what can be asked of a parsed resume and its semantic overlay."""

from __future__ import annotations

from loguru import logger

from cv_forge.models.resume import Resume, ResumeEntry
from cv_forge.models.semantics import SemanticOverlay


class ResumeStore:
    """Read-only query access over a resume and its semantic overlay."""

    def __init__(self, resume: Resume, semantics: SemanticOverlay) -> None:
        self._resume = resume
        self._semantics = semantics
        self._entries_by_id = {entry.id: entry for entry in resume.entries()}
        self._warn_of_unknown_ids()

    @property
    def resume(self) -> Resume:
        return self._resume

    @property
    def semantics(self) -> SemanticOverlay:
        return self._semantics

    def entry_by_id(self, entry_id: str) -> ResumeEntry | None:
        return self._entries_by_id.get(entry_id)

    def entry_label(self, entry_id: str) -> str:
        """What a person calls the entry, or its id when nothing names it."""
        entry = self.entry_by_id(entry_id)
        names = (getattr(entry, key, "") for key in ("name", "title", "position"))
        return next(filter(None, names), entry_id)

    def entries_by_topic(
        self, topic_id: str, *, include_descendants: bool = True
    ) -> list[str]:
        """The ids of the entries the overlay puts under a topic."""
        found = self._semantics.entries_by_topic(topic_id, include_descendants)
        return [entry_id for entry_id in found if entry_id in self._entries_by_id]

    def _warn_of_unknown_ids(self) -> None:
        unknown = sorted(
            self._semantics.all_referenced_ids() - set(self._entries_by_id)
        )
        if unknown:
            logger.warning(
                f"Semantic overlay references {len(unknown)} unknown entry IDs: "
                f"{unknown[:10]}{'...' if len(unknown) > 10 else ''}"
            )
