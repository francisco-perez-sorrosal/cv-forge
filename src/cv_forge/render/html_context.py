"""What the HTML page shows beyond the context every format shares.

Pure functions over the loaded data: no paths, no network, no clock.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date
from itertools import zip_longest

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import PersonalInfo, Profile, Project, Resume, WorkEntry
from cv_forge.models.semantics import RelationshipType

# Outcomes a role shows without its panel being opened.
VISIBLE_OUTCOMES_PER_ROLE = 3
# The profile entry that carries the address of the typeset PDF.
CV_PDF_NETWORK = "CV PDF"

# A calendar-versioned release tag: 2026.09.14, or 2026.09.14.2 for a later
# release on the same day.
_CALENDAR_TAG = re.compile(r"(\d{4})\.(\d{2})\.(\d{2})(?:\.\d+)?")
_FIRST_SENTENCE = re.compile(r".*?[.!?](?=\s|$)", re.DOTALL)


def html_page_context(
    store: ResumeStore, *, enrich: bool, release_tag: str | None
) -> dict:
    """Template variables that only the HTML page uses.

    `release_tag` is an input, never a clock: the same tag gives the same page.
    """
    resume = store.resume
    profiles = shown_profiles(resume.personal_info)
    return {
        "release_tag": release_tag,
        "pdf_link": pdf_link(resume.personal_info),
        "shown_profiles": profiles,
        "page_description": page_description(resume.personal_info),
        "structured_data": structured_data(resume, profiles, release_tag),
        "role_outcomes": {w.id: split_outcomes(w) for w in resume.work},
        "theses": theses_by_degree(store) if enrich else {},
    }


# --- Head: what search engines and link previews read ---


def shown_profiles(info: PersonalInfo) -> list[Profile]:
    """The profiles the page links to by name; the PDF has its own link."""
    return [p for p in info.profiles if p.url and p.network != CV_PDF_NETWORK]


def pdf_link(info: PersonalInfo) -> str:
    """Address of the typeset PDF, or '' when the data names none."""
    return next((p.url for p in info.profiles if p.network == CV_PDF_NETWORK), "")


def page_description(info: PersonalInfo) -> str:
    """One line about the person: name, title and the opening of their summary."""
    headline = ", ".join(part for part in (info.name, info.label) if part)
    opening = _FIRST_SENTENCE.match(info.summary.strip())
    parts = (headline, opening.group() if opening else info.summary.strip())
    return ". ".join(part for part in parts if part)


def structured_data(
    resume: Resume, profiles: list[Profile], release_tag: str | None
) -> dict:
    """The page as schema.org JSON-LD: a ProfilePage about the person.

    It repeats only what the page itself shows, with `profiles` the links the
    page displays. Email, phone and postal address stay out.
    """
    info = resume.personal_info
    schools = (resume.institution_by_id(e.institution_id) for e in resume.education)
    keywords = (k for group in resume.skills for s in group.skills for k in s.keywords)
    person = {
        "@type": "Person",
        "name": info.name,
        "jobTitle": info.label,
        "description": page_description(info),
        "sameAs": [p.url for p in profiles],
        "alumniOf": [
            {"@type": "EducationalOrganization", "name": name}
            for name in dict.fromkeys(school.name for school in schools if school)
        ],
        "knowsAbout": list(dict.fromkeys(keywords)),
        "knowsLanguage": [language.language for language in resume.languages],
    }
    modified = release_date(release_tag)
    return {
        "@context": "https://schema.org",
        "@type": "ProfilePage",
        **({"dateModified": modified} if modified else {}),
        "mainEntity": {name: value for name, value in person.items() if value},
    }


def release_date(release_tag: str | None) -> str | None:
    """ISO date of a calendar-versioned release tag; None for any other tag."""
    match = _CALENDAR_TAG.fullmatch(release_tag or "")
    if not match:
        return None
    try:
        return date(*(int(part) for part in match.groups())).isoformat()
    except ValueError:
        return None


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
