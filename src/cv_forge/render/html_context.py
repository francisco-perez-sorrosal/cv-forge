"""What the HTML page shows beyond the context every format shares.

Pure functions over the loaded data: no paths, no network, no clock.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import zip_longest

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import Project, WorkEntry
from cv_forge.models.semantics import RelationshipType

# Outcomes a role shows without its panel being opened.
VISIBLE_OUTCOMES_PER_ROLE = 3


def html_page_context(store: ResumeStore, *, enrich: bool) -> dict:
    """Template variables that only the HTML page uses."""
    return {
        "role_outcomes": {w.id: split_outcomes(w) for w in store.resume.work},
        "theses": theses_by_degree(store) if enrich else {},
    }


@dataclass(frozen=True)
class RoleOutcomes:
    """Where a role's project achievements are shown; each appears exactly once."""

    # On the role itself, readable without opening anything.
    visible: tuple[str, ...]
    # Project id -> the achievements left for that project's entry in the panel.
    in_panel: dict[str, tuple[str, ...]]


def split_outcomes(work: WorkEntry) -> RoleOutcomes:
    """Lead a role with its projects' first achievements; the rest stay in the panel.

    Projects take turns in data order, so the visible outcomes span the role's
    projects before any project shows a second one. A project's visible
    achievements are therefore always its first ones, and reordering them in
    the data is how an owner chooses what a reader sees first.
    """
    queues = [[(p.id, a) for a in p.achievements] for p in work.projects]
    in_turns = [pick for turn in zip_longest(*queues) for pick in turn if pick]
    leading = in_turns[:VISIBLE_OUTCOMES_PER_ROLE]
    shown = Counter(project_id for project_id, _ in leading)
    return RoleOutcomes(
        visible=tuple(achievement for _, achievement in leading),
        in_panel={p.id: tuple(p.achievements[shown[p.id] :]) for p in work.projects},
    )


def theses_by_degree(store: ResumeStore) -> dict[str, list[Project]]:
    """Education id -> the projects the semantic overlay records as supervised under it."""
    degree_ids = {e.id for e in store.resume.education}
    theses: dict[str, list[Project]] = {}
    for rel in store.semantics.relationships:
        if rel.type is not RelationshipType.supervised_by:
            continue
        project = store.entry_by_id(rel.source_id)
        if rel.target_id in degree_ids and isinstance(project, Project):
            theses.setdefault(rel.target_id, []).append(project)
    return theses
