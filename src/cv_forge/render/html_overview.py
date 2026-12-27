"""The overview: one tile per section, with its count and its highlights.

Pure functions over the loaded data. A tile's highlights are picked by the
rule its function states, never written: change the rule, not the text.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import groupby

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import Certificate, Project, Resume, WorkEntry
from cv_forge.models.semantics import RelationshipType
from cv_forge.render.html_intro import (
    LEDE_SENTENCES,
    employer_span,
    patents_noun,
    sentences_of,
)
from cv_forge.render.html_text import counted, html_period, project_label
from cv_forge.render.html_timeline import moment, years_span

# Highlights a tile shows before it is opened.
HIGHLIGHTS_PER_TILE = 3
# Words of a skill line or an interest quoted beside its name.
KEYWORDS_PER_HIGHLIGHT = 4
_SEPARATOR = " · "


@dataclass(frozen=True)
class Highlight:
    """One line on a closed tile: what it names, with a short label and a detail."""

    text: str
    label: str = ""
    detail: str = ""


@dataclass(frozen=True)
class Section:
    """A tile of the overview: a section of the CV, closed until a reader opens it."""

    # Public: `#<id>` opens the section, so an id is never renamed.
    id: str
    title: str
    # What the section holds, as the label of the control that opens it.
    counts: str
    highlights: tuple[Highlight, ...] = ()
    # Levels a reader can open, this one included.
    depth: int = 1
    # Position in the overview, as a two-digit reference: '01'.
    ref: str = ""


def sections(store: ResumeStore, shared: dict, depths: dict[str, int]) -> list[Section]:
    """The tiles in the order a CV is read; a section the data leaves empty has none.

    The order is the page's own: it is the same in every theme, and a theme
    never moves a tile. Inside a section the entries keep the data's order,
    which lists the newest first.
    """
    resume = store.resume
    research = (shared["academic_work"], shared["sorted_publications"])
    builders: tuple[Callable[[], Section | None], ...] = (
        lambda: _profile(resume),
        lambda: _experience(store, shared["industry_work"], depths),
        lambda: _research(*research, depths),
        lambda: _patents(resume),
        lambda: _skills(resume),
        lambda: _education(store),
        lambda: _courses(store),
        lambda: _leadership(resume),
        lambda: _activities(resume, shared),
        lambda: _languages(resume),
        lambda: _interests(resume),
    )
    built = [section for section in (build() for build in builders) if section]
    return [
        replace(section, ref=f"{position:02d}")
        for position, section in enumerate(built, start=1)
    ]


def _joined(*parts: str) -> str:
    return _SEPARATOR.join(part for part in parts if part)


def _deepest(roles: list[WorkEntry], depths: dict[str, int]) -> int:
    """Levels under a section of roles: itself, then as deep as its deepest role."""
    return 1 + max((depths.get(role.id, 0) for role in roles), default=0)


# --- Experience ---


def _experience(
    store: ResumeStore, roles: list[WorkEntry], depths: dict[str, int]
) -> Section | None:
    """Leads with the latest role, then the employer with the most roles."""
    if not roles:
        return None
    highlights = (
        _latest_role_highlight(store, roles),
        _main_employer_highlight(store, roles),
    )
    return Section(
        id="experience",
        title="Experience",
        counts=_joined(counted(len(roles), "role"), years_span(roles)),
        highlights=tuple(h for h in highlights if h),
        depth=_deepest(roles, depths),
    )


def _latest_role_highlight(
    store: ResumeStore, roles: list[WorkEntry]
) -> Highlight | None:
    dated = [role for role in roles if moment(role.start_date) is not None]
    if not dated:
        return None
    latest = max(dated, key=lambda role: moment(role.start_date))
    return Highlight(
        label="Latest" if latest.end_date else "Now",
        text=latest.position,
        detail=_joined(
            store.institution_name(latest.institution_id), html_period(latest)
        ),
    )


def _main_employer_highlight(
    store: ResumeStore, roles: list[WorkEntry]
) -> Highlight | None:
    """The employer that appears in the most roles, when it appears more than once."""
    per_employer: dict[str, int] = {}
    for role in roles:
        per_employer[role.institution_id] = per_employer.get(role.institution_id, 0) + 1
    employer, count = max(per_employer.items(), key=lambda item: item[1])
    if count < 2:
        return None
    span = employer_span(store, employer)
    return Highlight(
        label=span.period,
        text=span.name,
        detail=_joined(span.titles, counted(count, "role")),
    )


# --- Research and publications ---

MOST_CITED_SHOWN = 2


def _research(
    roles: list[WorkEntry], publications: list, depths: dict[str, int]
) -> Section | None:
    """Leads with the most cited papers, the most cited first."""
    if not (roles or publications):
        return None
    citations = sum(publication.citations for publication in publications)
    cited = sorted(
        (p for p in publications if p.citations),
        key=lambda p: p.citations,
        reverse=True,
    )
    return Section(
        id="research",
        title="Research and publications",
        counts=_joined(
            counted(len(roles), "role") if roles else "",
            counted(len(publications), "publication") if publications else "",
            counted(citations, "citation") if citations else "",
        ),
        highlights=tuple(
            Highlight(
                label=counted(paper.citations, "citation"),
                text=paper.name,
                detail=paper.publisher,
            )
            for paper in cited[:MOST_CITED_SHOWN]
        ),
        depth=_deepest(roles, depths),
    )


# --- The sections that open to their full content ---


def _skills(resume: Resume) -> Section | None:
    """Each area with a word from each of its lines, in the data's order."""
    if not resume.skills:
        return None
    return Section(
        id="skills",
        title="Skills",
        counts=counted(len(resume.skills), "area"),
        highlights=tuple(
            Highlight(text=group.name, detail=", ".join(_sample(group.skills)))
            for group in resume.skills[:HIGHLIGHTS_PER_TILE]
        ),
    )


def _sample(lines: list) -> list[str]:
    """The first keyword of each line, then the second of each, up to the limit.

    An area lists its lines by kind (tools, languages, cloud): the first words
    of the first line alone would show one kind and hide the others.
    """
    deepest = max((len(line.keywords) for line in lines), default=0)
    in_turn = [
        line.keywords[rank]
        for rank in range(deepest)
        for line in lines
        if rank < len(line.keywords)
    ]
    return in_turn[:KEYWORDS_PER_HIGHLIGHT]


def skill_levels_shown(resume: Resume, levels: dict[str, str]) -> dict[str, str]:
    """The levels to print beside the skill lines: every line's, or none.

    A level on some lines and not on others reads as a ranking the data does
    not make, so the page prints levels only when every line has one.
    """
    names = [line.name.lower() for group in resume.skills for line in group.skills]
    return levels if names and all(name in levels for name in names) else {}


def _patents(resume: Resume) -> Section | None:
    """Each patent by its title, in the data's order."""
    if not resume.patents:
        return None
    return Section(
        id="patents",
        title="Patents",
        counts=f"{len(resume.patents)} {patents_noun(resume)}",
        highlights=tuple(
            Highlight(label=patent.date, text=patent.title, detail=patent.status.value)
            for patent in resume.patents[:HIGHLIGHTS_PER_TILE]
        ),
    )


def _education(store: ResumeStore) -> Section | None:
    """The first degrees listed, each with its school."""
    resume = store.resume
    if not resume.education:
        return None
    return Section(
        id="education",
        title="Education",
        counts=counted(len(resume.education), "qualification"),
        highlights=tuple(
            Highlight(
                label=html_period(degree),
                text=degree_name(degree),
                detail=store.institution_name(degree.institution_id),
            )
            for degree in resume.education[:HIGHLIGHTS_PER_TILE]
        ),
    )


def degree_name(degree) -> str:
    """'Ph.D., Computer Science'; the field is left out where the title names it."""
    title, field = degree.study_type, degree.area
    if not field or field.lower() in title.lower():
        return title
    return ", ".join(part for part in (title, field) if part)


def _courses(store: ResumeStore) -> Section | None:
    """The first courses listed, each with who issued it."""
    courses = store.resume.certificates
    if not courses:
        return None
    return Section(
        id="courses",
        title="Courses and certifications",
        counts=counted(len(courses), "course"),
        highlights=tuple(
            Highlight(
                label=course.date,
                text=course.name,
                detail=store.institution_name(course.institution_id),
            )
            for course in courses[:HIGHLIGHTS_PER_TILE]
        ),
    )


def courses_by_date(resume: Resume) -> list[tuple[str, list[Certificate]]]:
    """The courses in the data's order, each run of one date under that date."""
    return [
        (day, list(run)) for day, run in groupby(resume.certificates, lambda c: c.date)
    ]


def _leadership(resume: Resume) -> Section | None:
    """Each area with what it covers, in the data's order."""
    if not resume.leadership:
        return None
    return Section(
        id="leadership",
        title="Leadership and communication",
        counts=counted(len(resume.leadership), "area"),
        highlights=tuple(
            Highlight(
                text=area.name, detail=_joined(*(item.label for item in area.items))
            )
            for area in resume.leadership[:HIGHLIGHTS_PER_TILE]
        ),
    )


def _activities(resume: Resume, shared: dict) -> Section | None:
    """Leads with talks given, then committer roles, open source and book reviews."""
    if not (
        resume.projects
        or resume.memberships
        or resume.conferences
        or resume.book_reviews
    ):
        return None
    conferences = shared["conference_list"]
    talks = [c for c in conferences if c.role == "speaker"]
    counts = (
        counted(len(conferences), "conference") if conferences else "",
        f"{len(talks)} as speaker" if talks else "",
        counted(len(resume.projects), "open source project") if resume.projects else "",
        counted(len(resume.book_reviews), "book review") if resume.book_reviews else "",
        counted(len(resume.memberships), "membership") if resume.memberships else "",
    )
    highlights = (
        [
            Highlight(label="Speaker", text=talk.name, detail=talk.location)
            for talk in talks
        ]
        + [
            Highlight(label="Committer", text=m.organization)
            for m in shared["committers"]
        ]
        + [Highlight(label="Open source", text=p.name) for p in resume.projects]
        + [
            Highlight(label="Book review", text=review.title, detail=review.author)
            for review in resume.book_reviews
        ]
    )
    return Section(
        id="activities",
        title="Activities",
        counts=_joined(*[part for part in counts if part][:HIGHLIGHTS_PER_TILE]),
        highlights=tuple(highlights[:HIGHLIGHTS_PER_TILE]),
    )


def _interests(resume: Resume) -> Section | None:
    """Each interest with its first keywords, in the data's order."""
    if not resume.interests:
        return None
    return Section(
        id="interests",
        title="Interests",
        counts=counted(len(resume.interests), "area"),
        highlights=tuple(
            Highlight(
                text=interest.name,
                detail=", ".join(interest.keywords[:KEYWORDS_PER_HIGHLIGHT]),
            )
            for interest in resume.interests[:HIGHLIGHTS_PER_TILE]
        ),
    )


def _languages(resume: Resume) -> Section | None:
    """The first languages listed, each with its fluency."""
    if not resume.languages:
        return None
    return Section(
        id="languages",
        title="Languages",
        counts=counted(len(resume.languages), "language"),
        highlights=tuple(
            Highlight(text=language.language, detail=language.fluency)
            for language in resume.languages[:HIGHLIGHTS_PER_TILE]
        ),
    )


def _profile(resume: Resume) -> Section | None:
    """A sentence of the summary the page has not opened with: see `_follow_up`."""
    info = resume.personal_info
    if not info.summary:
        return None
    following = sentences_of(info.summary)[LEDE_SENTENCES:]
    return Section(
        id="profile",
        title="Profile and goals",
        counts="Full profile",
        highlights=tuple(
            Highlight(text=sentence) for sentence in _follow_up(following, info.label)
        ),
    )


def _follow_up(sentences: list[str], headline: str) -> list[str]:
    """The first sentence that names the role in the headline, or else the first.

    The headline may be longer than the way the summary puts the role
    ('Principal Research Engineer' against 'As a Research Engineer'), so its
    last words are tried, from all of them down to the last two.
    """
    words = (headline or "").split()
    endings = [" ".join(words[start:]).lower() for start in range(len(words) - 1)]
    for ending in endings:
        naming = [sentence for sentence in sentences if ending in sentence.lower()]
        if naming:
            return naming[:1]
    return sentences[:1]


# --- What sits under the tiles ---


def disclosure_depths(resume: Resume, role_outcomes: dict) -> dict[str, int]:
    """Entry id -> levels a reader can open at that role or project.

    A project counts one level when it has a panel to open; a role counts one
    for its projects and one more when any of them opens further. An entry
    that shows all it has counts none.
    """
    depths: dict[str, int] = {}
    for role in resume.work:
        left = role_outcomes[role.id].in_panel
        for project in role.projects:
            depths[project.id] = (
                1 if project_label(project, len(left[project.id])) else 0
            )
        deepest = max((depths[project.id] for project in role.projects), default=0)
        depths[role.id] = 1 + deepest if role.projects else 0
    return depths


def publication_sources(store: ResumeStore) -> dict[str, list[Project]]:
    """Publication id -> the projects the semantic overlay records it came from."""
    sources: dict[str, list[Project]] = {}
    for relationship in store.semantics.relationships:
        if relationship.type is not RelationshipType.published_as:
            continue
        project = store.entry_by_id(relationship.source_id)
        if isinstance(project, Project):
            sources.setdefault(relationship.target_id, []).append(project)
    return sources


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
