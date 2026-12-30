"""The words of the CV, looked for in a posting before anybody reads it.

This orders the offers Claude has not read. It counts words and understands
nothing, so it is shown as what it is: the terms both sides use.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from functools import lru_cache
from itertools import chain

from cv_forge.models.resume import Resume
from cv_forge.models.semantics import SemanticOverlay

_TOKEN = re.compile(r"[a-z0-9][a-z0-9+#]*")
_IN_BRACKETS = re.compile(r"\(([^)]*)\)")
# What was last done long ago says less about the job to look for.
_YEARS_TO_HALVE = 5
# A posting lists tools by the dozen: naming one says little about the work.
_SKILL = 0.3
# A term in the title is what the job is about.
_TITLE = 3.0
# How often a term has to come up to count for half of what it can.
_TIMES_TO_HALF = 3

type Phrase = tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Term:
    """Something the person looks for or the CV names, and what it is worth."""

    name: str
    weight: float


type Found = Mapping[Term, float]


class Vocabulary:
    def __init__(
        self, resume: Resume, overlay: SemanticOverlay, focus: Iterable[str]
    ) -> None:
        """*focus* is what the person is after, in their own words."""
        self._by_first: dict[str, list[tuple[Phrase, Term]]] = {}
        known: set[Phrase] = set()
        wanted = ((word, (word,), 1.0) for word in focus)
        for name, words, weight in chain(wanted, _named(resume, overlay)):
            term = Term(name, weight)
            for phrase in map(_phrase, words):
                if phrase and phrase not in known:
                    known.add(phrase)
                    self._by_first.setdefault(phrase[0], []).append((phrase, term))

    def found_in(self, title: str, text: str, *, but: str = "") -> Found:
        """Each term that is used, with how much the job seems to be about it.

        *but* is the company: that it names itself says nothing.
        """
        times, titled = Counter(self._uses(text)), frozenset(self._uses(title))
        return {
            term: times[term] / (times[term] + _TIMES_TO_HALF)
            + (_TITLE if term in titled else 0)
            for term in times.keys() | titled
            if term.name.lower() != but.lower()
        }

    def _uses(self, text: str) -> Iterator[Term]:
        tokens = _phrase(text)
        begins = self._by_first
        for place in [i for i, token in enumerate(tokens) if token in begins]:
            for phrase, term in begins[tokens[place]]:
                if tokens[place : place + len(phrase)] == phrase:
                    yield term


def rarity(found: Iterable[Found]) -> Mapping[Term, float]:
    """How well each term tells offers apart: one that all use says nothing."""
    sets = list(found)
    seen = Counter(term for terms in sets for term in terms)
    return {term: math.log(1 + len(sets) / times) for term, times in seen.items()}


def _phrase(text: str) -> Phrase:
    return tuple(map(_singular, _TOKEN.findall(text.lower())))


@lru_cache(maxsize=1 << 16)
def _singular(token: str) -> str:
    plural = len(token) > 3 and token.endswith("s") and not token.endswith("ss")
    return token[:-1] if plural else token


def _named(
    resume: Resume, overlay: SemanticOverlay
) -> Iterator[tuple[str, Iterable[str], float]]:
    used = _last_used(resume, overlay)
    newest = max(used.values(), default=0)
    for topic in overlay.taxonomy.topics:
        if topic.id in used:
            age = newest - used[topic.id]
            weight = 0.5 ** (age / _YEARS_TO_HALVE)
            yield topic.label, (topic.label, *topic.aliases), weight
    for group in resume.skills:
        for line in group.skills:
            for keyword in line.keywords:
                bare = _IN_BRACKETS.sub("", keyword)
                yield bare.strip(), (bare, *_IN_BRACKETS.findall(keyword)), _SKILL


def _last_used(resume: Resume, overlay: SemanticOverlay) -> dict[str, int]:
    """The last year of the newest entry each topic is about."""
    years = dict(_years(resume))
    used: dict[str, int] = {}
    for entry in overlay.annotations:
        for topic in entry.topics:
            year = years.get(entry.entry_id, 0)
            used[topic.topic_id] = max(used.get(topic.topic_id, 0), year)
    return used


def _years(resume: Resume) -> Iterator[tuple[str, int]]:
    this_year = max((int(w.start_date[:4]) for w in resume.work), default=0)
    for work in resume.work:
        ended = int(work.end_date[:4] or this_year)
        yield work.id, ended
        for project in work.projects:
            yield project.id, ended
    for paper in resume.publications:
        yield paper.id, int(paper.release_date[:4] or 0)
    for patent in resume.patents:
        yield patent.id, int(patent.date[:4] or 0)
