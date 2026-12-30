"""Resolve a `TwoPageSpec` against the resume into what the layout prints.

Pure: models in, plain values out. The layout (`cv.typ`) reads the result as
JSON, so no text of the data is ever parsed as Typst markup.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from itertools import groupby

from cv_forge.models.resume import PersonalInfo, Project, Resume, WorkEntry
from cv_forge.models.two_page import Emphasis, ProjectPick, Statement, TwoPageSpec
from cv_forge.render.html_intro import contact_link

WELL_CITED = 100
_FIGURE = r"[+]?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?%"
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


class TwoPageSpecError(ValueError):
    """The spec names things the resume does not hold; `problems` lists them."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def two_page_content(
    resume: Resume, spec: TwoPageSpec, contact_stand_in: str
) -> dict[str, object]:
    """Everything the layout prints. Raises `TwoPageSpecError` on any bad pick."""
    # Ids first: the rest is looked up by them.
    if unknown := [*_unknown_ids(resume, spec), *_unknown_keywords(resume, spec)]:
        raise TwoPageSpecError(unknown)

    info = resume.personal_info
    text = _TextPicker(resume, spec.emphasis)
    work = {w.id: w for w in resume.work}
    content = {
        "name": info.name,
        "headline": info.label,
        "place": ", ".join(p for p in (info.location.city, info.location.region) if p),
        "links": _links(info, contact_stand_in),
        "summary": text.runs(spec.summary),
        "experience": _by_job(
            {
                **_heading(resume, work[pick.role]),
                "team": work[pick.role].department,
                "statements": [text.statement(s) for s in pick.statements],
                "projects": [text.project(p) for p in pick.projects],
            }
            for pick in spec.experience
        ),
        "earlier": [
            {
                **_heading(resume, work[pick.role]),
                "statement": text.statement(pick.statement),
            }
            for pick in spec.earlier
        ],
        "patents": _patents(resume, spec.patents),
        "publications": _publications(resume, spec.publications),
        "skills": [line.model_dump() for line in spec.skills],
        "education": _education(resume, spec.education),
    }
    if problems := text.problems():
        raise TwoPageSpecError(problems)
    return content


# --- What the spec may name ---


def _unknown_ids(resume: Resume, spec: TwoPageSpec) -> Iterator[str]:
    roles = {w.id for w in resume.work}
    projects = {p.id for w in resume.work for p in w.projects}
    statements = [s for pick in spec.experience for s in pick.statements]
    statements += [pick.statement for pick in spec.earlier]
    named = {
        "role": (roles, [pick.role for pick in (*spec.experience, *spec.earlier)]),
        "project": (
            projects,
            [
                p.project if isinstance(p, ProjectPick) else p
                for pick in spec.experience
                for p in pick.projects
            ],
        ),
        "project or role": (roles | projects, [s.source for s in statements]),
        "patent": ({p.id for p in resume.patents}, spec.patents),
        "publication": ({p.id for p in resume.publications}, spec.publications),
        "degree": ({e.id for e in resume.education}, spec.education),
    }
    for kind, (known, picked) in named.items():
        yield from (f'no {kind} has the id "{i}"' for i in picked if i not in known)


def _unknown_keywords(resume: Resume, spec: TwoPageSpec) -> Iterator[str]:
    known = {k for g in resume.skills for line in g.skills for k in line.keywords}
    for line in spec.skills:
        for keyword in line.keywords:
            if keyword not in known:
                yield f'skill "{keyword}" ({line.label}) is not in the resume'


# --- Text: statements and emphasis ---


class _TextPicker:
    """Finds statements and marks phrases, noting every pick that matches nothing."""

    def __init__(self, resume: Resume, emphasis: Emphasis) -> None:
        self._entries: dict[str, WorkEntry | Project] = {
            entry.id: entry for w in resume.work for entry in (w, *w.projects)
        }
        self._italic = frozenset(emphasis.italic)
        self._phrases = {*emphasis.bold, *emphasis.italic}
        # Longest first: a phrase wins over a shorter one it opens with.
        phrases = sorted(self._phrases, key=len, reverse=True)
        self._marks = re.compile("|".join([*map(re.escape, phrases), _FIGURE]))
        self._printed: set[str] = set()
        self._unmatched: list[str] = []

    def problems(self) -> list[str]:
        unused = sorted(self._phrases - self._printed)
        return self._unmatched + [f'emphasis "{p}" is not in the text' for p in unused]

    def runs(self, text: str) -> list[dict[str, str]]:
        """*text* cut into plain, bold and italic runs."""
        runs, at = [], 0
        for mark in self._marks.finditer(text):
            self._printed.add(mark[0])
            style = "italic" if mark[0] in self._italic else "bold"
            runs.append({"text": text[at : mark.start()], "style": "plain"})
            runs.append({"text": mark[0], "style": style})
            at = mark.end()
        runs.append({"text": text[at:], "style": "plain"})
        return [run for run in runs if run["text"]]

    def project(self, pick: str | ProjectPick) -> dict[str, object]:
        if isinstance(pick, ProjectPick):
            project = self._entries[pick.project]
            told = [self._find(pick.project, begins) for begins in pick.begins]
        else:
            project = self._entries[pick]
            told = [project.description, *project.achievements]
        text = self.runs(" ".join(told))
        return {"name": project.name, "url": project.url, "text": text}

    def statement(self, pick: Statement) -> list[dict[str, str]]:
        entry = self._entries[pick.source]
        prefix = f"{entry.name}: " if pick.named and isinstance(entry, Project) else ""
        return self.runs(prefix + self._find(pick.source, pick.begins))

    def _find(self, source: str, begins: str) -> str:
        """The statement of *source* that opens so; '' and a problem otherwise."""
        said = statements_of(self._entries[source])
        # A statement that opens a longer one is named by its whole text.
        found = [s for s in said if s == begins] or [
            s for s in said if s.startswith(begins)
        ]
        if len(found) == 1:
            return found[0]
        count = "several statements begin" if found else "no statement begins"
        self._unmatched.append(f'{source}: {count} "{begins}"')
        return ""


def statements_of(entry: WorkEntry | Project) -> list[str]:
    """The sentences of the prose, each outcome whole, and highlights.

    A highlight may open with a label ("Advisory: ..."); it can be picked with
    the label or, where the role's title already says it, without.
    """
    prose = entry.description if isinstance(entry, Project) else entry.summary
    outcomes = entry.achievements if isinstance(entry, Project) else []
    unlabelled = [h.split(": ", 1)[1] for h in entry.highlights if ": " in h]
    sentences = filter(None, _SENTENCE_BREAK.split(prose))
    return list(dict.fromkeys([*sentences, *outcomes, *entry.highlights, *unlabelled]))


# --- Entries as the layout reads them ---


def _heading(resume: Resume, work: WorkEntry) -> dict[str, str]:
    start, end = work.start_date[:4], work.end_date[:4]
    return {
        "position": work.position,
        "employer": _institution(resume, work.institution_id),
        "start": start,
        "end": end,
        "period": _period(start, end),
    }


def _by_job(roles: Iterable[dict]) -> list[dict[str, object]]:
    """Teams under one heading while the title and the employer stay the same."""
    jobs = []
    for (position, employer), group in groupby(
        roles, key=lambda role: (role["position"], role["employer"])
    ):
        teams = list(group)
        ends = [team["end"] for team in teams]
        jobs.append(
            {
                "position": position,
                "employer": employer,
                "period": _period(
                    min(team["start"] for team in teams),
                    max(ends) if all(ends) else "",
                ),
                "teams": teams,
            }
        )
    return jobs


def _patents(resume: Resume, ids: list[str]) -> list[dict[str, str]]:
    known = {p.id: p for p in resume.patents}
    return [
        {
            "title": p.title,
            "number": p.number,
            "status": p.status.value,
            "date": p.date,
            "url": p.url,
        }
        for p in (known[i] for i in ids)
    ]


def _publications(resume: Resume, ids: list[str]) -> list[dict[str, object]]:
    known = {p.id: p for p in resume.publications}
    return [
        {
            "year": p.release_date[:4],
            "name": p.name,
            "url": p.url,
            "publisher": p.publisher,
            "citations": p.citations,
            "well_cited": p.citations >= WELL_CITED,
        }
        for p in (known[i] for i in ids)
    ]


def _education(resume: Resume, ids: list[str]) -> list[dict[str, str]]:
    known = {e.id: e for e in resume.education}
    return [
        {
            "degree": e.study_type,
            "area": e.area,
            "school": _institution(resume, e.institution_id),
            "location": e.location,
            "period": _period(e.start_date[:4], e.end_date[:4]),
        }
        for e in (known[i] for i in ids)
    ]


def _links(info: PersonalInfo, contact_stand_in: str) -> list[dict[str, str]]:
    """The header's links. One without words is an icon everybody knows."""
    urls = {p.network: p.url for p in info.profiles}
    links = [
        ("mail", "Contact", contact_stand_in, contact_link(info)),
        ("linkedin", "LinkedIn", "", urls.get("LinkedIn", "")),
        ("github", "GitHub", "", urls.get("GitHub", "")),
        ("scholar", "Google Scholar", "Scholar", urls.get("Google Scholar", "")),
        ("document", "Full CV", "Full CV", info.url),
    ]
    return [
        {"icon": icon, "name": name, "label": label, "url": url}
        for icon, name, label, url in links
        if url
    ]


def _institution(resume: Resume, institution_id: str) -> str:
    institution = resume.institution_by_id(institution_id)
    return institution.name if institution else institution_id


def _period(start: str, end: str) -> str:
    return start if start == end else f"{start}–{end or 'Now'}"
