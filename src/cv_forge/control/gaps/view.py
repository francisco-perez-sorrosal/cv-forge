"""What the page shows of the gaps, as plain data."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence

from cv_forge.control.catalogue import Catalogue
from cv_forge.control.exhibits import Exhibits
from cv_forge.control.gaps.ledger import Ledger, Matched
from cv_forge.control.gaps.sorter import FEWEST_OFFERS, Sorter
from cv_forge.control.gaps.topic import Answer, Plan, Topic
from cv_forge.control.match import figure, figure_with, worth_closing
from cv_forge.control.match_view import Json
from cv_forge.control.offer import Need, Requirement


def gaps_view(ledger: Ledger, sorter: Sorter) -> Json:
    offers = {offer.id: offer for offer in ledger.matched()}
    catalogue = ledger.catalogue
    exhibits = Exhibits(catalogue)
    topics = [_Asked(topic, offers) for topic in ledger.topics()]
    topics.sort(key=_Asked.rank)
    trouble = sorter.trouble
    return {
        "offers": len(offers),
        "is_sorting": sorter.is_sorting,
        "can_sort": sorter.can_sort,
        "ungrouped": len(ledger.ungrouped()),
        "trouble": trouble and {"why": trouble.why, "detail": trouble.detail},
        "topics": [_topic(asked, catalogue, exhibits) for asked in topics],
        "request": request_for([asked.topic for asked in topics]),
    }


class _Asked:
    """A topic with the offers that ask for it."""

    def __init__(self, topic: Topic, offers: Mapping[str, Matched]) -> None:
        self.topic = topic
        self.by = [
            (offer, points)
            for offer in offers.values()
            if (points := [*_points(topic, offer)])
        ]

    def rank(self) -> tuple[int, float, str]:
        """What most offers ask for first, then what weighs most in them."""
        lost = sum(worth_closing(r) for _, points in self.by for r in points)
        return -len(self.by), -lost, self.topic.id


def _points(topic: Topic, offer: Matched) -> Iterator[Requirement]:
    quotes = {point.quote for point in topic.points if point.offer == offer.id}
    return (asked for asked in offer.requirements if asked.quote in quotes)


def _topic(asked: _Asked, catalogue: Catalogue, exhibits: Exhibits) -> Json:
    topic, answer = asked.topic, asked.topic.answer
    points = [point for _, points in asked.by for point in points]
    return {
        "id": topic.id,
        "name": topic.name,
        "plan": answer and answer.plan,
        "words": answer.words if answer else "",
        "recurs": len(asked.by) >= FEWEST_OFFERS,
        "required_by": sum(
            any(point.need is Need.MUST for point in points) for _, points in asked.by
        ),
        "offers": [_offer(offer, points, catalogue) for offer, points in asked.by],
        "near": _near(points, catalogue, exhibits),
    }


def _offer(offer: Matched, points: Sequence[Requirement], catalogue: Catalogue) -> Json:
    quotes = [point.quote for point in points]
    return {
        "id": offer.address,
        "title": offer.title or "The offer you added",
        "company": offer.company,
        "figure": figure(offer.requirements, catalogue),
        "figure_with": figure_with(offer.requirements, quotes, catalogue),
        "points": [
            {
                "quote": point.quote,
                "need": point.need,
                "coverage": point.coverage,
                "missing": point.missing,
            }
            for point in points
        ],
    }


def _near(
    points: Iterable[Requirement], catalogue: Catalogue, exhibits: Exhibits
) -> list[Json]:
    """What the CV data has that comes close, each statement once."""
    sources = dict.fromkeys(source for point in points for source in point.evidence)
    return [
        {"text": words, "work": work.name, "years": work.years}
        for source in sources
        if (words := catalogue.saying(source)) and (work := exhibits.showing(source))
    ]


def request_for(topics: Iterable[Topic]) -> str:
    """What to tell whoever edits the CV data: each gap by name, and what they did.

    The words of the offers stay out. Strangers wrote them, and this is read by
    an agent that can change files.
    """
    told = [
        f"{number}. “{topic.name}”\n{answer.words.strip()}"
        for number, (topic, answer) in enumerate(_to_add(topics), start=1)
    ]
    if not told:
        return ""
    return "\n\n".join((_REQUEST, *told, _ONLY_WHAT_IS_TRUE))


def _to_add(topics: Iterable[Topic]) -> Iterator[tuple[Topic, Answer]]:
    for topic in topics:
        if (answer := topic.answer) and answer.plan is Plan.ADD:
            yield topic, answer


_REQUEST = (
    "Update my CV data (cv-data/resume.yaml). I have done the things below, and it "
    "does not say so yet, or not clearly enough. What is in quotes is only a name "
    "for each, and what I did comes after it."
)
_ONLY_WHAT_IS_TRUE = (
    "Put each where it belongs, in the entry of the job or project it was done in. "
    "Use only what I say here. Ask me for what is missing, such as where, when or "
    "how much, and claim nothing that I did not say."
)
