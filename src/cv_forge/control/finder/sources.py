"""The public job boards of companies: where each is, and how to read it.

Three vendors publish a company's open jobs at an address of their own, for
anybody and without an account. Each says the same things in other words; what
comes out of here is a `Posting`, whichever board it was on.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from html import unescape
from typing import Annotated, Any
from urllib.parse import parse_qs, quote, unquote, urlsplit

from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
)

from cv_forge.control.finder.plain_text import text_of
from cv_forge.control.finder.posting import Posting
from cv_forge.control.offer import Frozen

# Ten times what a long offer has. The agent reads it, and that costs.
LONGEST_TEXT = 60_000
_MONEY = r"\$\s?(?:\d{2,3},\d{3}|\d{2,3}[Kk])(?:\.\d\d)?"
_PAY = re.compile(rf"({_MONEY})(?:\s?USD)?\s*(?:-|–|—|to)\s*({_MONEY})")
_REMOTE = re.compile(r"\bremote\b", re.IGNORECASE)
_BETWEEN_PLACES = re.compile(r"\s*[;|•]\s*|\s+or\s+")


class Vendor(StrEnum):
    ASHBY = "ashby"
    GREENHOUSE = "greenhouse"
    LEVER = "lever"


_ADDRESSES = {
    Vendor.ASHBY: "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true",
    Vendor.GREENHOUSE: "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    Vendor.LEVER: "https://api.lever.co/v0/postings/{}?mode=json",
}
# The pages people see, by the end of their host's name.
_PAGES = {
    "ashbyhq.com": Vendor.ASHBY,
    "greenhouse.io": Vendor.GREENHOUSE,
    "lever.co": Vendor.LEVER,
}


class Source(Frozen):
    """One company's board."""

    vendor: Vendor
    # Goes into an address: nothing in it may lead anywhere else.
    token: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,79}$")
    company: str = Field(min_length=1, max_length=80)

    @property
    def id(self) -> str:
        return f"{self.vendor}:{self.token}"

    @property
    def address(self) -> str:
        return _ADDRESSES[self.vendor].format(quote(self.token))


class UnreadableError(ValueError):
    """The board answered with something that is not a list of jobs."""


def vendor_at(host: str) -> Vendor | None:
    """Who runs the job boards at *host*, if anybody known here does."""
    ends = (v for end, v in _PAGES.items() if f".{host}".endswith(f".{end}"))
    return next(ends, None)


def source_at(link: str, company: str = "") -> Source:
    """The board behind the link of a job page. Raises `ValueError`."""
    address = urlsplit(link.strip())
    vendor = vendor_at(address.hostname or "")
    token = unquote(next(filter(None, address.path.split("/")), ""))
    if token == "embed":
        # A board shown inside the company's own site names it beside the path.
        token = parse_qs(address.query).get("for", [""])[0]
    if vendor is None or not token:
        raise ValueError(
            "Paste a link to a job or a board on ashbyhq.com, greenhouse.io or "
            "lever.co, with the company in it."
        )
    name = company.strip() or token.replace("-", " ").capitalize()
    return Source(vendor=vendor, token=token, company=name)


@dataclass(frozen=True, slots=True)
class Listed:
    """A job on a board before its text is read, which is most of the work."""

    id: str
    title: str
    places: tuple[str, ...]
    is_remote: bool
    url: str
    # As the board states it: '' when only the text may say.
    pay: str
    posted_on: date | None
    read: Callable[[], str]
    # A job can be on a board's list and not be meant for the public.
    is_listed: bool = True


@dataclass(frozen=True, slots=True)
class Listing:
    """What a board answered: every job it has, and the wanted ones in full."""

    ids: frozenset[str]
    postings: tuple[Posting, ...]


def listing_in(
    source: Source, answer: bytes, wants: Callable[[Listed], bool]
) -> Listing:
    """Read a board. A job that makes no sense is left out."""
    shape, listed = _READERS[source.vendor]
    jobs = _jobs_in(answer)
    found, unread = [], set()
    for job in jobs:
        try:
            found.append(listed(shape.model_validate(job)))
        except (ValueError, OverflowError, OSError):
            # It is on the board all the same: an offer kept from it is not gone.
            if isinstance(job, dict) and "id" in job:
                unread.add(f"{source.id}:{job['id']}")
    if jobs and not found:
        raise UnreadableError("its jobs are written in a way this program cannot read")
    open_now = [job for job in found if job.is_listed]
    wanted = (_posting(source, job) for job in open_now if wants(job))
    return Listing(
        ids=frozenset(_id(source, job) for job in open_now) | unread,
        postings=tuple(posting for posting in wanted if posting.text),
    )


def _id(source: Source, job: Listed) -> str:
    return f"{source.id}:{job.id}"


def _jobs_in(answer: bytes) -> list[Any]:
    """The list itself, or the one under "jobs". Millions of bytes: no model."""
    try:
        whole = json.loads(answer)
    except ValueError:
        whole = None
    jobs = whole.get("jobs") if isinstance(whole, dict) else whole
    if not isinstance(jobs, list):
        raise UnreadableError("it did not answer with a list of jobs")
    return jobs


def _posting(source: Source, job: Listed) -> Posting:
    text = job.read().strip()[:LONGEST_TEXT]
    return Posting(
        id=_id(source, job),
        source=source.id,
        company=source.company,
        title=job.title,
        places=job.places,
        is_remote=job.is_remote,
        url=job.url if job.url.startswith("https://") else "",
        pay=job.pay or _pay_in(text),
        posted_on=job.posted_on,
        text=text,
    )


# --- What each vendor writes ---

# A field that is there and empty is written as null.
Text = Annotated[str, BeforeValidator(lambda value: value or "")]
type Many[T] = Annotated[list[T], BeforeValidator(lambda value: value or [])]


class _Named(BaseModel):
    name: Text = ""


class _GreenhouseJob(BaseModel):
    id: int
    title: str
    location: _Named | None = None
    absolute_url: Text = ""
    first_published: datetime | None = None
    content: Text = ""


class _Place(BaseModel):
    location: Text = ""


class _AshbyPay(BaseModel):
    compensationTierSummary: Text = ""


class _AshbyJob(BaseModel):
    id: str
    title: str
    location: Text = ""
    secondaryLocations: Many[_Place] = []
    workplaceType: Text = ""
    isRemote: bool | None = None
    isListed: bool = True
    publishedAt: datetime | None = None
    jobUrl: Text = ""
    descriptionPlain: Text = ""
    compensation: _AshbyPay | None = None


class _LeverPlaces(BaseModel):
    location: Text = ""
    allLocations: Many[Text] = []


class _LeverList(BaseModel):
    text: Text = ""
    content: Text = ""


class _LeverPay(BaseModel):
    min: float | None = None
    max: float | None = None
    currency: Text = ""


class _LeverJob(BaseModel):
    id: str
    text: str
    categories: _LeverPlaces | None = None
    workplaceType: Text = ""
    createdAt: int | None = None
    hostedUrl: Text = ""
    descriptionPlain: Text = ""
    lists: Many[_LeverList] = []
    additionalPlain: Text = ""
    salaryRange: _LeverPay | None = None


def _greenhouse(job: _GreenhouseJob) -> Listed:
    where = job.location.name if job.location else ""
    return Listed(
        id=str(job.id),
        title=_line(job.title),
        places=_places(_BETWEEN_PLACES.split(where)),
        # Greenhouse has no field for it.
        is_remote=bool(_REMOTE.search(where)),
        url=job.absolute_url,
        pay="",
        posted_on=_day(job.first_published),
        read=lambda: text_of(unescape(job.content)),
    )


def _ashby(job: _AshbyJob) -> Listed:
    paid = job.compensation.compensationTierSummary if job.compensation else ""
    # `isRemote` is also true of hybrid jobs: it counts only when it is alone.
    kind = job.workplaceType
    return Listed(
        id=job.id,
        title=_line(job.title),
        places=_places([job.location, *(p.location for p in job.secondaryLocations)]),
        is_remote=kind == "Remote" or (not kind and bool(job.isRemote)),
        url=job.jobUrl,
        pay=paid.split(" • ")[0] if "$" in paid else "",
        posted_on=_day(job.publishedAt),
        read=lambda: job.descriptionPlain,
        is_listed=job.isListed,
    )


def _lever(job: _LeverJob) -> Listed:
    where = job.categories or _LeverPlaces()
    made = job.createdAt and datetime.fromtimestamp(job.createdAt / 1000, UTC)

    def read() -> str:
        lists = (f"{part.text}\n{text_of(part.content)}" for part in job.lists)
        return "\n\n".join((job.descriptionPlain, *lists, job.additionalPlain))

    return Listed(
        id=job.id,
        title=_line(job.text),
        places=_places(where.allLocations or [where.location]),
        is_remote=job.workplaceType == "remote",
        url=job.hostedUrl,
        pay=_lever_pay(job.salaryRange),
        posted_on=_day(made),
        read=read,
    )


def _lever_pay(pay: _LeverPay | None) -> str:
    if pay is None or pay.currency != "USD" or not pay.min or not pay.max:
        return ""
    return f"${pay.min:,.0f} – ${pay.max:,.0f}"


_READERS: dict[Vendor, tuple[type[BaseModel], Callable[[Any], Listed]]] = {
    Vendor.GREENHOUSE: (_GreenhouseJob, _greenhouse),
    Vendor.ASHBY: (_AshbyJob, _ashby),
    Vendor.LEVER: (_LeverJob, _lever),
}


def _line(text: str) -> str:
    return " ".join(text.split())


def _day(moment: datetime | int | None) -> date | None:
    return moment.date() if isinstance(moment, datetime) else None


def _places(named: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(filter(None, map(_line, named))))


def _pay_in(text: str) -> str:
    """The first range of dollars the text states: usually the base salary."""
    found = _PAY.search(text)
    return f"{found[1]} – {found[2]}" if found else ""
