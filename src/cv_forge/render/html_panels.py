"""What a reader finds on opening an entry, and what its closed face shows.

Pure functions over the loaded data.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import groupby, zip_longest

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import Certificate, Project, Resume, WorkEntry
from cv_forge.models.semantics import RelationshipType
from cv_forge.render.html_text import project_label

# Outcomes a role shows without its panel being opened.
VISIBLE_OUTCOMES_PER_ROLE = 3

# --- Roles: outcomes in view, the rest one action away ---


@dataclass(frozen=True)
class RoleOutcomes:
    """Where a role's project achievements are shown; each appears exactly once."""

    # On the role itself, readable without opening anything.
    visible: tuple[str, ...]
    # Project id -> the achievements left for that project's entry in the panel.
    in_panel: dict[str, tuple[str, ...]]

    @property
    def panel_count(self) -> int:
        """How many achievements a reader meets only by opening the panel."""
        return sum(len(left) for left in self.in_panel.values())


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


def disclosure_depths(
    resume: Resume, outcomes: Mapping[str, RoleOutcomes]
) -> dict[str, int]:
    """Entry id -> levels a reader can open at that role or project.

    A project counts one level when it has a panel to open; a role counts one
    for its projects and one more when any of them opens further. An entry
    that shows all it has counts none.
    """
    depths: dict[str, int] = {}
    for role in resume.work:
        left = outcomes[role.id].in_panel
        for project in role.projects:
            depths[project.id] = (
                1 if project_label(project, len(left[project.id])) else 0
            )
        deepest = max((depths[project.id] for project in role.projects), default=0)
        depths[role.id] = 1 + deepest if role.projects else 0
    return depths


# --- Research, education and courses ---


def publication_sources(store: ResumeStore) -> dict[str, list[Project]]:
    """Publication id -> the projects it came from."""
    return _projects_by_target(store, RelationshipType.published_as)


def theses_by_degree(store: ResumeStore) -> dict[str, list[Project]]:
    """Education id -> the projects supervised under it."""
    return _projects_by_target(store, RelationshipType.supervised_by)


def _projects_by_target(
    store: ResumeStore, kind: RelationshipType
) -> dict[str, list[Project]]:
    """Entry id -> the projects the semantic overlay relates to it in this way."""
    projects: dict[str, list[Project]] = {}
    for relationship in store.semantics.relationships:
        source = store.entry_by_id(relationship.source_id)
        if relationship.type is kind and isinstance(source, Project):
            projects.setdefault(relationship.target_id, []).append(source)
    return projects


def publication_dates(resume: Resume) -> dict[str, str]:
    """Publication id -> the date to print beside its venue.

    A venue often ends with its year ("ACL 2019"). The date is left out
    where the venue already says it, so no year is printed twice.
    """
    return {
        publication.id: publication.release_date
        for publication in resume.publications
        if publication.release_date
        and publication.release_date not in publication.publisher
    }


def citation_shares(resume: Resume) -> dict[str, str]:
    """Publication id -> its citations as a share of the most cited paper's.

    A custom property, '--share:0.5522', for a theme that draws the count.
    """
    most = max(
        (publication.citations for publication in resume.publications), default=0
    )
    if not most:
        return {}
    return {
        publication.id: f"--share:{publication.citations / most:.4f}"
        for publication in resume.publications
    }


def courses_by_date(resume: Resume) -> list[tuple[str, list[Certificate]]]:
    """The courses in the data's order, each run of one date under that date."""
    return [
        (day, list(run)) for day, run in groupby(resume.certificates, lambda c: c.date)
    ]
