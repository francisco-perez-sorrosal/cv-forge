"""The content of one tailored CV, and what may and may not be in it.

A `TailoredCv` holds references, never career facts: ids of statements, papers,
patents and degrees, and keywords the resume lists. The only wording of its own
is the summary, and each of its sentences names what it rests on.

`problems` is the gate. It finds what makes a CV untrue or impossible to print:
no edit may add one, whoever makes it, and no version that has one is printed.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from itertools import groupby
from typing import Annotated

from pydantic import Field, StringConstraints, ValidationError

from cv_forge.control.catalogue import Catalogue, Statement
from cv_forge.control.offer import Frozen
from cv_forge.models.resume import EntryId
from cv_forge.models.two_page import (
    EarlierRole,
    Emphasis,
    ProjectPick,
    RolePick,
    SkillLine,
    TwoPageSpec,
)
from cv_forge.models.two_page import Statement as Pick
from cv_forge.render.renderers import CONTACT_STAND_IN
from cv_forge.render.sentences import sentences_of
from cv_forge.render.two_page.content import TwoPageSpecError, two_page_content
from cv_forge.typeset.two_page import Layout

# A figure with what it counts in: "5%" and "$5 million" are not "5".
_FIGURE = re.compile(
    r"(?P<currency>[$€£]?)(?P<number>\d+(?:[.,]\d+)*)"
    r"(?:\s?(?P<sign>%|percent\b)|(?P<letter>[kmbx])\b"
    r"|[\s-](?P<scale>thousand|million|billion)\b)?",
    re.IGNORECASE,
)
_UNITS = {"percent": "%", "k": "thousand", "m": "million", "b": "billion"}
_NUMBER_WORDS = {
    word: str(number)
    for number, word in enumerate(
        "two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(),
        start=2,
    )
} | {
    word: str(number)
    for number, word in zip(
        range(30, 101, 10),
        "thirty forty fifty sixty seventy eighty ninety hundred".split(),
        strict=True,
    )
}
# Amounts without a number: they have to stand in a source as they are.
_AMOUNTS = frozenset(
    "tens dozens hundreds thousands millions billions "
    "doubled tripled quadrupled halved twice".split()
)
_WORD = re.compile(r"[a-z]+")
_LONGEST_QUOTE = 60


class Sentence(Frozen):
    """A sentence of the summary and the ids of what it rests on."""

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    cites: tuple[str, ...] = Field(min_length=1)


class TailoredCv(Frozen):
    layout: Layout = Layout.TYPST
    summary: tuple[Sentence, ...] = Field(min_length=1)
    picks: tuple[str, ...] = Field(min_length=1)
    # Picks that print their project's name first, because they need it.
    named: tuple[str, ...] = ()
    # Why a statement was picked, for the reader who asks. Never printed.
    reasons: Mapping[str, str] = {}
    bold: tuple[str, ...] = ()
    skills: tuple[SkillLine, ...] = ()
    patents: tuple[str, ...] = ()
    publications: tuple[str, ...] = ()
    education: tuple[str, ...] = ()

    @property
    def opening(self) -> str:
        return " ".join(sentence.text for sentence in self.summary)


def public_cv(catalogue: Catalogue) -> TailoredCv:
    """The public two-page CV: where every tailored one starts."""
    public = catalogue.public
    ids = {fact.text: fact.id for fact in catalogue.facts.values()}
    sentences = sentences_of(public.summary)
    return TailoredCv(
        summary=tuple(Sentence(text=s, cites=(ids[s],)) for s in sentences),
        picks=tuple(catalogue.public_picks()),
        named=tuple(catalogue.public_named()),
        bold=tuple(public.emphasis.bold),
        skills=tuple(public.skills),
        patents=tuple(public.patents),
        publications=tuple(public.publications),
        education=tuple(public.education),
    )


def prints(cv: TailoredCv, source: str, catalogue: Catalogue) -> bool:
    """Whether *cv* says what the statement or fact *source* says."""
    if line := catalogue.skill_lines.get(source):
        printed = {word for shown in cv.skills for word in shown.keywords}
        return not printed.isdisjoint(line.keywords)
    cited = {i for sentence in cv.summary for i in sentence.cites}
    lists = (cv.picks, cited, cv.patents, cv.publications, cv.education)
    return any(source in listed for listed in lists)


class Edit(Frozen):
    """The parts of a CV to replace. A part left out stays as it is."""

    layout: Layout | None = None
    summary: tuple[Sentence, ...] | None = Field(default=None, min_length=1)
    picks: tuple[str, ...] | None = Field(default=None, min_length=1)
    named: tuple[str, ...] | None = None
    reasons: Mapping[str, str] | None = None
    bold: tuple[str, ...] | None = None
    skills: tuple[SkillLine, ...] | None = None
    patents: tuple[str, ...] | None = None
    publications: tuple[str, ...] | None = None
    education: tuple[str, ...] | None = None

    def applied_to(self, cv: TailoredCv) -> TailoredCv:
        parts = {name: getattr(self, name) for name in type(self).model_fields}
        changed = cv.model_copy(
            update={name: part for name, part in parts.items() if part is not None}
        )
        picked = frozenset(changed.picks)
        reasons = {**cv.reasons, **changed.reasons}
        return changed.model_copy(
            update={
                "named": tuple(i for i in changed.named if i in picked),
                "reasons": {i: why for i, why in reasons.items() if i in picked},
            }
        )


# --- What may not be printed ---


def problems(cv: TailoredCv, catalogue: Catalogue) -> list[str]:
    """Every reason *cv* cannot be printed, for whoever wrote it to correct."""
    untrue = [
        *_unknown("statement", cv.picks, catalogue.statements),
        *_unknown("patent", cv.patents, catalogue.patents),
        *_unknown("publication", cv.publications, catalogue.papers),
        *_unknown("degree", cv.education, catalogue.degrees),
        *_unknown("skill label", (s.label for s in cv.skills), catalogue.skill_labels),
        *_unknown(
            "skill", (k for s in cv.skills for k in s.keywords), catalogue.keywords
        ),
        *_repeated(cv, catalogue),
        *_unsupported(cv, catalogue),
    ]
    return untrue or _refused_by_the_layout(cv, catalogue)


def _refused_by_the_layout(cv: TailoredCv, catalogue: Catalogue) -> list[str]:
    """What only shows when the content is put together."""
    try:
        printed(cv, catalogue)
    except TwoPageSpecError as error:
        return error.problems
    except ValidationError as error:
        return [
            f"{'.'.join(map(str, wrong['loc']))}: {wrong['msg']}"
            for wrong in error.errors()
        ]
    return []


def _unknown(kind: str, named: Iterable[str], known: Iterable[str]) -> Iterator[str]:
    names = frozenset(known)
    for name in named:
        if name not in names:
            yield f'the CV data has no {kind} "{name}"'


def _repeated(cv: TailoredCv, catalogue: Catalogue) -> Iterator[str]:
    for kind, ids, titles in (
        ("statement", cv.picks, {i: s.text for i, s in catalogue.statements.items()}),
        ("patent", cv.patents, catalogue.patents),
        ("publication", cv.publications, catalogue.papers),
        ("degree", cv.education, catalogue.degrees),
        ("skill label", [line.label for line in cv.skills], {}),
        ("skill", [k for line in cv.skills for k in line.keywords], {}),
    ):
        for repeated in (i for i, times in Counter(ids).items() if times > 1):
            yield f'{kind} "{_shortened(titles.get(repeated, repeated))}" is there twice'
    picked = [catalogue.statements[i] for i in cv.picks if i in catalogue.statements]
    for one in picked:
        for other in picked:
            if one.id != other.id and says_the_same(one, other):
                yield (
                    f'"{_shortened(one.text)}" is already said by '
                    f'"{_shortened(other.text)}"'
                )


def _shortened(text: str) -> str:
    """Enough of *text* to know it again: a person reads this too."""
    return text if len(text) <= _LONGEST_QUOTE else f"{text[:_LONGEST_QUOTE]}…"


def says_the_same(shorter: Statement, longer: Statement) -> bool:
    """Whether *longer* holds the words of *shorter*, from the same entry."""
    return (
        shorter.source == longer.source
        and len(shorter.text) < len(longer.text)
        and shorter.text.rstrip(".") in longer.text
    )


def _unsupported(cv: TailoredCv, catalogue: Catalogue) -> Iterator[str]:
    for sentence in cv.summary:
        yield from _unknown(
            "statement or fact",
            sentence.cites,
            {*catalogue.statements, *catalogue.facts},
        )
        if stray := unsupported_figures(sentence, catalogue):
            yield (
                f"{', '.join(stray)}: not in what this sentence cites: "
                f'"{sentence.text}"'
            )


def unsupported_figures(sentence: Sentence, catalogue: Catalogue) -> list[str]:
    """Figures of *sentence* that nothing it cites states."""
    sources = [catalogue.saying(i) or "" for i in sentence.cites]
    known = {meant for source in sources for meant, _ in _figures(source)}
    stray = (said for meant, said in _figures(sentence.text) if meant not in known)
    return list(dict.fromkeys(stray))


def _figures(text: str) -> Iterator[tuple[str, str]]:
    """Each figure of *text*: in one spelling, to compare, and as it is written."""
    for found in _FIGURE.finditer(text):
        unit = (found["sign"] or found["letter"] or found["scale"] or "").lower()
        meant = f"{found['currency']}{found['number']} {_UNITS.get(unit, unit)}"
        yield meant.strip(), found[0].strip()
    for word in _WORD.findall(text.lower()):
        if word in _NUMBER_WORDS:
            yield _NUMBER_WORDS[word], word
        elif word in _AMOUNTS:
            yield word, word


def missing_roles(cv: TailoredCv, catalogue: Catalogue) -> list[str]:
    """Jobs of the public CV that this one leaves out: a gap a reader may see."""
    told = {catalogue.statements[i].role for i in cv.picks if i in catalogue.statements}
    return [role for role in catalogue.public_roles if role not in told]


# --- What it prints ---


def printed(cv: TailoredCv, catalogue: Catalogue) -> dict[str, object]:
    """What the layouts print. *cv* must have no problems."""
    return two_page_content(
        catalogue.resume, two_page_spec(cv, catalogue), CONTACT_STAND_IN
    )


def two_page_spec(cv: TailoredCv, catalogue: Catalogue) -> TwoPageSpec:
    picked = [catalogue.statements[i] for i in cv.picks]
    # A stable sort: within a job the order is the one chosen.
    picked.sort(key=lambda statement: catalogue.role_order[statement.role])
    short = _told_in_a_line(picked, catalogue)
    experience, earlier = [], []
    for role, group in groupby(picked, key=lambda statement: statement.role):
        told = list(group)
        if role in short:
            statement = _pick(told[0], cv.named)
            earlier.append(EarlierRole(role=EntryId(role), statement=statement))
        elif catalogue.roles[role].by_project:
            experience.append(RolePick(role=EntryId(role), projects=_projects(told)))
        else:
            statements = [_pick(statement, cv.named) for statement in told]
            experience.append(RolePick(role=EntryId(role), statements=statements))
    italic = catalogue.public.emphasis.italic
    texts = [cv.opening, *(statement.text for statement in picked)]
    marked = _marked([*cv.bold, *italic], texts)
    return TwoPageSpec(
        summary=cv.opening,
        emphasis=Emphasis(
            bold=[phrase for phrase in cv.bold if phrase in marked],
            italic=[phrase for phrase in italic if phrase in marked],
        ),
        experience=experience,
        earlier=earlier,
        patents=list(cv.patents),
        publications=list(cv.publications),
        skills=list(cv.skills),
        education=list(cv.education),
    )


def _told_in_a_line(picked: list[Statement], catalogue: Catalogue) -> set[str]:
    """Jobs the public CV tells in a line, unless this one says more of them.

    A CV needs a job told in full: with none, no job is told in a line.
    """
    told = Counter(statement.role for statement in picked)
    short = {p.role for p in catalogue.public.earlier if told[p.role] == 1}
    return short if short != set(told) else set()


def _marked(phrases: Iterable[str], texts: Iterable[str]) -> frozenset[str]:
    """The phrases that print marked: inside a longer one, a phrase does not."""
    longest_first = sorted(filter(None, set(phrases)), key=len, reverse=True)
    if not longest_first:
        return frozenset()
    marks = re.compile("|".join(map(re.escape, longest_first)))
    return frozenset(found for text in texts for found in marks.findall(text))


def _pick(statement: Statement, named: tuple[str, ...]) -> Pick:
    return Pick.model_validate(
        {
            "from": statement.source,
            "begins": statement.text,
            "named": statement.id in named,
        }
    )


def _projects(told: list[Statement]) -> list[EntryId | ProjectPick]:
    """One paragraph a project, in the order the projects first come up."""
    by_project: dict[str, list[str]] = {}
    for statement in told:
        by_project.setdefault(statement.source, []).append(statement.text)
    return [
        ProjectPick(project=EntryId(project), begins=texts)
        for project, texts in by_project.items()
    ]


# --- What changed ---


@dataclass(frozen=True, slots=True)
class Difference:
    """What separates two versions, as a reader would tell it."""

    added: tuple[str, ...]
    dropped: tuple[str, ...]
    reordered: bool
    summary: bool
    details: tuple[str, ...]


def difference(before: TailoredCv, after: TailoredCv) -> Difference:
    kept_before = [i for i in before.picks if i in after.picks]
    kept_after = [i for i in after.picks if i in before.picks]
    named = {
        "layout": "Layout",
        "skills": "Skills",
        "patents": "Patents",
        "publications": "Publications",
        "education": "Education",
        "bold": "Emphasis",
        "named": "Project names",
    }
    return Difference(
        added=tuple(i for i in after.picks if i not in before.picks),
        dropped=tuple(i for i in before.picks if i not in after.picks),
        reordered=kept_before != kept_after,
        summary=before.opening != after.opening,
        details=tuple(
            name
            for field, name in named.items()
            if getattr(before, field) != getattr(after, field)
        ),
    )
