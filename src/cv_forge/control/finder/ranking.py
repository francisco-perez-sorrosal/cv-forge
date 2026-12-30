"""The order of the offers nobody has read, by the words they share with the CV."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from cv_forge.control.finder.vocabulary import Found, Term, rarity

_MOST_TERMS = 4
_WORD = re.compile(r"[a-z0-9+#]+")
# Words that begin alike say the same thing twice: "agent", "agentic".
_ALIKE = 4


class Ranking:
    def __init__(self) -> None:
        self._found: dict[str, Found] = {}
        self._scores: dict[str, float] | None = None
        self._rarity: Mapping[Term, float] = {}

    def learn(self, found: Mapping[str, Found]) -> None:
        self._found |= found
        self._scores = None

    def forget(self, ids: Iterable[str]) -> None:
        for name in ids:
            self._found.pop(name, None)
        self._scores = None

    def score(self, name: str) -> float:
        return self._settled().get(name, 0.0)

    def terms(self, name: str) -> tuple[str, ...]:
        """What counted most, each thing said once."""
        self._settled()
        found = self._found.get(name, {})
        by_worth = sorted(found, key=lambda t: self._worth(t, found), reverse=True)
        told: list[str] = []
        begun: set[str] = set()
        for term in by_worth:
            beginnings = {w[:_ALIKE] for w in _WORD.findall(term.name.lower())}
            if beginnings.isdisjoint(begun):
                told.append(term.name)
                begun |= beginnings
            if len(told) == _MOST_TERMS:
                break
        return tuple(told)

    def _settled(self) -> Mapping[str, float]:
        """Every score. One posting more changes what is rare for all of them."""
        if self._scores is None:
            self._rarity = rarity(self._found.values())
            self._scores = {
                name: sum(self._worth(term, found) for term in found)
                for name, found in self._found.items()
            }
        return self._scores

    def _worth(self, term: Term, found: Found) -> float:
        return term.weight * self._rarity[term] * found[term]
