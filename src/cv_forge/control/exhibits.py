"""The parts of the CV that show something: jobs, projects, skills, papers.

A statement or a fact is one sentence. Seen from an offer, what counts is where
it comes from: the project it was done in, and how long ago.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from cv_forge.control.catalogue import Catalogue, Role
from cv_forge.models.resume import Education

_MOST_CAPABILITIES = 3


@dataclass(frozen=True, slots=True)
class Exhibit:
    id: str
    name: str
    # The employer, the school, the group of skills: where to look for it.
    place: str = ""
    years: str = ""
    # What it is about, in the words of the CV data.
    capabilities: tuple[str, ...] = ()


_SUMMARY = Exhibit("summary", "The summary of your CV")


class Exhibits:
    """Every exhibit of the CV, newest work first, found by what it says."""

    def __init__(self, catalogue: Catalogue) -> None:
        self._catalogue = catalogue
        self._by_source: Mapping[str, Exhibit] = dict(_exhibits(catalogue))
        ids = dict.fromkeys(e.id for e in self._by_source.values())
        self._places = {name: place for place, name in enumerate(ids)}

    def showing(self, source: str) -> Exhibit | None:
        """Where the statement or fact *source* comes from, if it still exists."""
        statement = self._catalogue.statements.get(source)
        if statement is None and source not in self._catalogue.facts:
            return None
        return self._by_source.get(statement.source if statement else source, _SUMMARY)

    def order(self, exhibit: Exhibit) -> int:
        return self._places.get(exhibit.id, len(self._places))


def _exhibits(catalogue: Catalogue) -> Iterator[tuple[str, Exhibit]]:
    resume, about = catalogue.resume, _capabilities(catalogue)
    for work in resume.work:
        role = catalogue.roles[work.id]
        for project in work.projects:
            told = Exhibit(
                id=project.id,
                name=project.name,
                place=_employer(role),
                years=role.years,
                capabilities=about.get(project.id, ()),
            )
            yield project.id, told
        own = Exhibit(
            work.id, role.title, role.employer, role.years, about.get(work.id, ())
        )
        yield work.id, own
    for line in catalogue.skill_lines.values():
        listed = line.keywords[: _MOST_CAPABILITIES + 1]
        yield line.id, Exhibit(line.id, line.label, line.group, "", listed)
    papers = Exhibit("papers", "Papers")
    for source in ("count#papers", *catalogue.papers):
        yield source, papers
    patents = Exhibit("patents", "Patents")
    for source in ("count#patents", *catalogue.patents):
        yield source, patents
    for degree in resume.education:
        yield degree.id, _degree(degree, catalogue)


def _employer(role: Role) -> str:
    # The person's own projects have no employer that says anything.
    return "" if role.by_project else role.employer


def _degree(degree: Education, catalogue: Catalogue) -> Exhibit:
    school = catalogue.resume.institution_by_id(degree.institution_id)
    return Exhibit(
        id=degree.id,
        name=catalogue.degrees[degree.id],
        place=school.name if school else "",
        years=f"{degree.start_date[:4]}–{degree.end_date[:4]}",
    )


def _capabilities(catalogue: Catalogue) -> dict[str, tuple[str, ...]]:
    """What each entry is about, the main thing first."""
    labels = {topic.id: topic.label for topic in catalogue.overlay.taxonomy.topics}
    about = {}
    for entry in catalogue.overlay.annotations:
        topics = sorted(entry.topics, key=lambda t: (not t.primary, -t.confidence))
        named = (labels.get(topic.topic_id) for topic in topics)
        about[entry.entry_id] = tuple(filter(None, named))[:_MOST_CAPABILITIES]
    return about
