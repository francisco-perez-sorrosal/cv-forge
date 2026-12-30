"""Everything a tailored CV may say, each piece under a short id.

A statement's id is its entry's id and a digest of its words. It survives new
statements around it, and stops resolving when the sentence itself changes:
a draft can then never print words the CV no longer says.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from functools import cached_property

from cv_forge.models.resume import Project, Resume, WorkEntry
from cv_forge.models.semantics import SemanticOverlay
from cv_forge.models.two_page import ProjectPick, TwoPageSpec
from cv_forge.render.sentences import sentences_of
from cv_forge.render.two_page.content import statements_of

_DIGEST_LENGTH = 5


@dataclass(frozen=True, slots=True)
class Statement:
    """One sentence of the resume that a CV can print."""

    id: str
    text: str
    source: str
    entry: str
    role: str
    # The same highlight is listed with its label and without: this is the
    # second. A CV may hold it, but only the first is offered.
    unlabelled: bool = False


@dataclass(frozen=True, slots=True)
class Fact:
    """Something a summary may rest on that is not a statement to pick."""

    id: str
    text: str


@dataclass(frozen=True, slots=True)
class SkillsLine:
    """Skills the resume lists under one label."""

    id: str
    label: str
    group: str
    keywords: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Role:
    id: str
    title: str
    employer: str
    years: str
    # Told through its projects: each prints as one paragraph under its name.
    by_project: bool


@dataclass(frozen=True)
class Catalogue:
    """The resume and the public two-page CV, indexed for picking."""

    resume: Resume
    public: TwoPageSpec
    # What each entry is about, for showing. No rule rests on it.
    overlay: SemanticOverlay = field(default_factory=SemanticOverlay)
    statements: Mapping[str, Statement] = field(init=False)
    facts: Mapping[str, Fact] = field(init=False)
    roles: Mapping[str, Role] = field(init=False)

    def __post_init__(self) -> None:
        roles = {role.id: role for role in _roles(self.resume, self.public)}
        statements = {s.id: s for s in _statements(self.resume, roles)}
        facts = {fact.id: fact for fact in _facts(self.resume, self.public)}
        for name, value in (
            ("roles", roles),
            ("statements", statements),
            ("facts", facts),
        ):
            object.__setattr__(self, name, value)

    @cached_property
    def role_order(self) -> Mapping[str, int]:
        """Newest first, as the resume lists them."""
        return {role: place for place, role in enumerate(self.roles)}

    @cached_property
    def public_roles(self) -> tuple[str, ...]:
        picks = (*self.public.experience, *self.public.earlier)
        return tuple(pick.role for pick in picks)

    @cached_property
    def public_sentences(self) -> frozenset[str]:
        return frozenset(sentences_of(self.public.summary))

    @cached_property
    def keywords(self) -> frozenset[str]:
        groups = self.resume.skills
        return frozenset(k for g in groups for line in g.skills for k in line.keywords)

    @cached_property
    def skill_labels(self) -> frozenset[str]:
        """Names a line of skills may carry: a label is wording too."""
        own = {line.name for group in self.resume.skills for line in group.skills}
        return frozenset(own | {line.label for line in self.public.skills})

    @cached_property
    def skill_lines(self) -> Mapping[str, SkillsLine]:
        """The lists of skills, each under the id of the fact that states it."""
        return {line.id: line for line in _skill_lines(self.resume)}

    @cached_property
    def papers(self) -> Mapping[str, str]:
        return {p.id: p.name for p in self.resume.publications}

    @cached_property
    def patents(self) -> Mapping[str, str]:
        return {p.id: p.title for p in self.resume.patents}

    @cached_property
    def degrees(self) -> Mapping[str, str]:
        return {
            e.id: ", ".join(filter(None, (e.study_type, e.area)))
            for e in self.resume.education
        }

    def saying(self, source: str) -> str | None:
        """The words behind the id of a statement or a fact."""
        found = self.statements.get(source) or self.facts.get(source)
        return found.text if found else None

    def public_picks(self) -> Iterator[str]:
        """The statements of the public two-page CV, in its order."""
        for pick in self.public.experience:
            for statement in pick.statements:
                yield self._beginning(statement.source, statement.begins)
            for project in pick.projects:
                yield from self._told(project)
        for earlier in self.public.earlier:
            yield self._beginning(earlier.statement.source, earlier.statement.begins)

    def public_named(self) -> Iterator[str]:
        """Those of `public_picks` that print their project's name first."""
        for pick in self.public.experience:
            for statement in pick.statements:
                if statement.named:
                    yield self._beginning(statement.source, statement.begins)

    def _told(self, pick: str | ProjectPick) -> Iterator[str]:
        if isinstance(pick, ProjectPick):
            for begins in pick.begins:
                yield self._beginning(pick.project, begins)
        else:
            yield from (
                s.id
                for s in self.statements.values()
                if s.source == pick and not s.unlabelled
            )

    def _beginning(self, source: str, begins: str) -> str:
        own = [s for s in self.statements.values() if s.source == source]
        exact = (s.id for s in own if s.text == begins)
        opening = (s.id for s in own if s.text.startswith(begins))
        return next(exact, None) or next(opening)


def _roles(resume: Resume, public: TwoPageSpec) -> Iterator[Role]:
    by_project = {pick.role for pick in public.experience if pick.projects}
    for work in resume.work:
        institution = resume.institution_by_id(work.institution_id)
        start, end = work.start_date[:4], work.end_date[:4] or "now"
        yield Role(
            id=work.id,
            title=work.position,
            employer=institution.name if institution else work.institution_id,
            years=start if start == end else f"{start}–{end}",
            by_project=work.id in by_project,
        )


def _statements(resume: Resume, roles: Mapping[str, Role]) -> Iterator[Statement]:
    for work in resume.work:
        # A role told through its projects has no room for words of its own.
        own = () if roles[work.id].by_project else (work,)
        for entry in (*own, *work.projects):
            said = statements_of(entry)
            for text in said:
                yield Statement(
                    id=f"{entry.id}#{_digest(text)}",
                    text=text,
                    source=entry.id,
                    entry=_name(entry),
                    role=work.id,
                    unlabelled=any(s.endswith(f": {text}") for s in said),
                )


def _name(entry: WorkEntry | Project) -> str:
    return entry.name if isinstance(entry, Project) else entry.position


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:_DIGEST_LENGTH]


def _facts(resume: Resume, public: TwoPageSpec) -> Iterator[Fact]:
    """Titles, dates and counts: what a summary states and no statement says."""
    for sentence in sentences_of(public.summary):
        yield Fact(f"summary#{_digest(sentence)}", sentence)
    papers, patents = len(resume.publications), len(resume.patents)
    yield Fact("count#papers", f"{papers} papers")
    yield Fact("count#patents", f"{patents} US patents")
    for work in resume.work:
        institution = resume.institution_by_id(work.institution_id)
        employer = institution.name if institution else work.institution_id
        period = f"{work.start_date[:4]} to {work.end_date[:4] or 'now'}"
        yield Fact(work.id, f"{work.position}, {employer}, {period}")
    for degree in resume.education:
        school = resume.institution_by_id(degree.institution_id)
        said = (degree.study_type, degree.area, school.name if school else "")
        years = f"{degree.start_date[:4]} to {degree.end_date[:4]}"
        yield Fact(degree.id, ", ".join(filter(None, (*said, years))))
    for paper in resume.publications:
        cited = f"cited {paper.citations} times" if paper.citations else ""
        said = (paper.name, paper.publisher, paper.release_date[:4], cited)
        yield Fact(paper.id, ", ".join(filter(None, said)))
    for patent in resume.patents:
        said = (patent.title, patent.number, patent.status.value, patent.date)
        yield Fact(patent.id, ", ".join(filter(None, said)))
    for line in _skill_lines(resume):
        yield Fact(line.id, f"{line.label}: {', '.join(line.keywords)}")


def _skill_lines(resume: Resume) -> Iterator[SkillsLine]:
    for group in resume.skills:
        for line in group.skills:
            if line.keywords:
                yield SkillsLine(
                    id=f"skills#{_digest(f'{group.name}/{line.name}')}",
                    label=line.name,
                    group=group.name,
                    keywords=tuple(line.keywords),
                )
