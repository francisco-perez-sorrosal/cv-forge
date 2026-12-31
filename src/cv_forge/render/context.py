"""What every template is given: the resume, split and ordered for printing."""

from __future__ import annotations

from collections import defaultdict
from functools import partial
from typing import Any

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import (
    InstitutionType,
    Location,
    PersonalInfo,
    Resume,
    WorkEntry,
)
from cv_forge.models.semantics import RelationshipType
from cv_forge.models.tailoring import TailoringSpec
from cv_forge.render.html_intro import contact_link
from cv_forge.render.sections import SECTION_NAMES

# The email address and phone number stay out of every rendered format. This
# stands in for them wherever a contact detail would print.
CONTACT_STAND_IN = "Ask me"

_ACADEMIC_ROLES = frozenset({"researcher", "phd candidate"})
# The relationships a project prints as links to what came of it.
_OUTCOMES = frozenset(
    {
        RelationshipType.published_as,
        RelationshipType.patented_as,
        RelationshipType.presented_at,
    }
)

type Context = dict[str, Any]


def template_context(store: ResumeStore, *, enrich: bool) -> Context:
    """What the full CV prints. *enrich* adds what the semantic overlay knows."""
    resume = store.resume
    return {
        "resume": resume,
        "institution_name": store.resume.institution_name,
        "employer_name": partial(_employer_name, store),
        "industry_work": [w for w in resume.work if not is_academic_work(w, store)],
        "academic_work": [w for w in resume.work if is_academic_work(w, store)],
        "sorted_publications": sorted(
            resume.publications, key=lambda p: p.release_date, reverse=True
        ),
        "total_citations": sum(p.citations for p in resume.publications),
        "project_links": project_links(store) if enrich else {},
        "skill_levels": (
            _levels_for_every_line(resume, skill_levels(store)) if enrich else {}
        ),
        # Every section, in the one order all formats share. A tailored
        # render replaces both with what its spec asks for.
        "included_sections": list(SECTION_NAMES),
        "profile_override": "",
        **_contact(resume.personal_info),
        **_conferences(resume),
        **_memberships(resume),
    }


def role_context(work: WorkEntry, store: ResumeStore, *, enrich: bool) -> Context:
    """What one role prints by itself, in Markdown."""
    return {
        "w": work,
        "institution_name": store.resume.institution_name,
        "project_links": project_links(store) if enrich else {},
    }


def tailored_context(store: ResumeStore, spec: TailoringSpec) -> Context:
    """The template context of a CV tailored to one job.

    The same templates print it as print the full CV. The spec decides which
    sections they print and in what order (`section_order`), which roles and
    projects are left out (`entry_emphasis`, weight 0) and, when it gives one,
    the profile (`profile_override`). Nothing is enriched: a tailored CV
    stays on what the job asks about.
    """
    context = template_context(store, enrich=False)
    left_out = {e.entry_id for e in spec.entry_emphasis if e.weight == 0}
    in_order = sorted(spec.section_order, key=lambda section: section.position)
    return {
        **context,
        "industry_work": _work_without(left_out, context["industry_work"]),
        "academic_work": _work_without(left_out, context["academic_work"]),
        "included_sections": [s.section_name for s in in_order if s.include],
        "profile_override": spec.profile_override,
    }


def _work_without(left_out: set[str], work: list[WorkEntry]) -> list[WorkEntry]:
    """The roles without those *left_out*, and without their projects that are."""
    return [
        w.model_copy(
            update={"projects": [p for p in w.projects if p.id not in left_out]}
        )
        for w in work
        if w.id not in left_out
    ]


def is_academic_work(work: WorkEntry, store: ResumeStore) -> bool:
    """Whether a role counts as research: at a university, and as a researcher.

    Other roles at a university (lecturer, sysadmin) count as industry.
    """
    institution = store.resume.institution_by_id(work.institution_id)
    if institution is None or institution.type is not InstitutionType.university:
        return False
    return any(role.lower() in _ACADEMIC_ROLES for role in work.roles)


def _employer_name(store: ResumeStore, work: WorkEntry) -> str:
    """The employer as the data wants it shown, or the team and who it is at."""
    if work.employer_display:
        return work.employer_display
    institution = store.resume.institution_name(work.institution_id)
    return f"{work.department} @ {institution}" if work.department else institution


def _contact(info: PersonalInfo) -> Context:
    link = contact_link(info)
    place = info.location.city and ", ".join(
        filter(None, (info.location.city, info.location.region))
    )
    ask = link and f"[{CONTACT_STAND_IN}]({link})"
    return {
        "contact_parts": [*filter(None, (place, ask))],
        "contact_stand_in": CONTACT_STAND_IN,
        "contact_link": link,
        "address_lines": _address_lines(info.location),
        "profile_links": [f"[{p.network}]({p.url})" for p in info.profiles if p.url],
    }


def _address_lines(location: Location) -> list[str]:
    """The postal address as the lines the header prints, without empty parts."""
    locality = " ".join(filter(None, (location.postal_code, location.city)))
    locality = ", ".join(filter(None, (locality, location.region)))
    if locality and location.country_code:
        locality = f"{locality} ({location.country_code})"
    return [*filter(None, (location.address, locality or location.country_code))]


def _conferences(resume: Resume) -> Context:
    """Those attended, newest first, and the years each one was reviewed for."""
    years = defaultdict(list)
    attended = []
    for conference in resume.conferences:
        if conference.role == "reviewer":
            years[conference.name].append(conference.start_date)
        else:
            attended.append(conference)
    return {
        "reviewer_groups": [
            {"name": name, "years": " and ".join(sorted(reviewed))}
            for name, reviewed in years.items()
        ],
        "conference_list": sorted(attended, key=lambda c: c.start_date, reverse=True),
    }


def _memberships(resume: Resume) -> Context:
    """What was contributed to, apart from what was only belonged to."""
    committers, members = [], []
    for membership in resume.memberships:
        is_committer = membership.role.lower() == "committer"
        (committers if is_committer else members).append(membership)
    return {"committers": committers, "members": members}


# --- What the semantic overlay adds ---


def project_links(store: ResumeStore) -> dict[str, list[Context]]:
    """Project id -> the publications, patents and talks that came of it."""
    links = defaultdict(list)
    for relationship in store.semantics.relationships:
        target = store.entry_by_id(relationship.target_id)
        if relationship.type in _OUTCOMES and target:
            links[relationship.source_id].append(
                {
                    "type": relationship.type.value,
                    "label": store.entry_label(relationship.target_id),
                    "target": target,
                }
            )
    return dict(links)


def skill_levels(store: ResumeStore) -> dict[str, str]:
    """Name of a skill, in lower case -> the level to print beside it."""
    levels = {}
    for proficiency in store.semantics.skill_proficiency:
        topic = store.semantics.taxonomy.topic_by_id(proficiency.topic_id)
        if topic:
            level = proficiency.level.value.title()
            levels |= {name.lower(): level for name in (topic.label, *topic.aliases)}
    return levels


def _levels_for_every_line(resume: Resume, levels: dict[str, str]) -> dict[str, str]:
    """The levels to print beside the skill lines: every line's, or none.

    A level is recorded per topic, and a line gets one only when its name is a
    topic's. Printed for some lines and not for others it reads as a ranking
    the data does not make, so no format prints levels unless every line has
    one.
    """
    names = [line.name.lower() for group in resume.skills for line in group.skills]
    return levels if names and all(name in levels for name in names) else {}
