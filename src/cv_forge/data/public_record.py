"""What the public record says about the papers and patents of the CV.

Two sources, each asked only for what it is good at. Google Scholar counts the
citations of a paper. Google Patents says whether an application was granted:
Scholar lists patents too, but it can show one as an application months after
its grant.

Both pages are read at addresses their sites' robots.txt leaves open to
programs, one request each, under the HTTP client's own name. Scholar still
turns programs away at times. That is reported, never worked around: a profile
page saved from a browser can be read instead.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

import httpx2

from cv_forge.data.release import ca_context
from cv_forge.models.resume import Resume

SCHOLAR_HOST = "scholar.google.com"
# The most a profile lists on one page. The address of a second page is one
# that Scholar's robots.txt closes to programs.
SCHOLAR_PAGE_SIZE = 100
TIMEOUT_SECONDS = 30.0

_PATENT_SOURCE = re.compile(r"^[A-Z]{2} Patent (?:App\. )?([\d/,]*\d)")
_GRANT_PUBLICATION = re.compile(r"^Publication of ([A-Z]{2}\d+B\d?)$")
_CHARSET = re.compile(rb"charset=[\"']?([\w-]+)")
_VOID_ELEMENTS = frozenset(
    "area base br col embed hr img input link meta source track wbr".split()
)


class PublicRecordError(RuntimeError):
    """A public page could not be read, or does not say what it should."""


class PageRefusedError(PublicRecordError):
    """The site answered, and turned the request away."""


@dataclass(frozen=True, slots=True)
class ScholarWork:
    """One line of a Google Scholar profile."""

    title: str
    citations: int
    year: str
    # Set when the line is a patent or an application: its number, as printed.
    patent_number: str | None


@dataclass(frozen=True, slots=True)
class Grant:
    number: str
    year: str
    url: str


@dataclass(frozen=True, slots=True)
class PatentRecord:
    """What Google Patents says of one application, granted or not."""

    application_number: str
    grant: Grant | None


def digits(number: str) -> str:
    """A patent or application number without the marks that group its digits."""
    return re.sub(r"\D", "", number)


# --- Reading pages ---


def fetch_page(url: str) -> bytes:
    try:
        response = httpx2.get(
            url, timeout=TIMEOUT_SECONDS, follow_redirects=True, verify=ca_context()
        )
    except httpx2.HTTPError as exc:
        raise PublicRecordError(f"{url}: {type(exc).__name__}: {exc}") from exc
    if response.status_code in (403, 429):
        raise PageRefusedError(f"{url}: HTTP {response.status_code}")
    if response.status_code != 200:
        raise PublicRecordError(f"{url}: HTTP {response.status_code}")
    return response.content


def scholar_profile_url(resume: Resume) -> str:
    """The address of the profile the resume links to, with all its works."""
    for profile in resume.personal_info.profiles:
        address = urlsplit(profile.url)
        user = parse_qs(address.query).get("user")
        if address.hostname == SCHOLAR_HOST and user:
            return (
                f"https://{SCHOLAR_HOST}/citations"
                f"?user={user[0]}&hl=en&pagesize={SCHOLAR_PAGE_SIZE}"
            )
    raise PublicRecordError(
        f"personal_info.profiles has no {SCHOLAR_HOST} address with a user id"
    )


def read_patent(url: str) -> PatentRecord:
    """The record at *url*: the page of an application or of a granted patent."""
    page = _parse(fetch_page(url))
    application = _application_number(page, url)
    grant = _grant_on(page, url)
    if grant is None and (publication := _grant_publication(page)):
        grant_url = f"https://patents.google.com/patent/{publication}/en"
        grant_page = _parse(fetch_page(grant_url))
        grant = _grant_on(grant_page, grant_url)
        if grant is None or _application_number(grant_page, grant_url) != application:
            raise PublicRecordError(f"{grant_url} is not the grant of {application}")
    return PatentRecord(application_number=application, grant=grant)


# --- What a Scholar profile says ---


def parse_scholar_profile(content: bytes) -> tuple[ScholarWork, ...]:
    """Every work the profile lists. Raises rather than return a wrong count."""
    rows: list[list[_Element]] = []
    for element in _parse(content).elements:
        if "gsc_a_tr" in element.names:
            rows.append([])
        elif rows:
            rows[-1].append(element)
    if not rows:
        raise PublicRecordError("the page is not a Google Scholar profile with works")
    return tuple(_work(row) for row in rows)


def _work(row: list[_Element]) -> ScholarWork:
    title = _first(row, "gsc_a_at")
    count = _first(row, "gsc_a_ac")
    if count and not count.isdecimal():
        raise PublicRecordError(f'"{title}" has "{count}" for a citation count')
    # The line under the title names the authors, the next one the source.
    sources = [element.text for element in row if "gs_gray" in element.names][1:2]
    patent = _PATENT_SOURCE.match(sources[0]) if sources else None
    return ScholarWork(
        title=title,
        citations=int(count or 0),
        year=_first(row, "gsc_a_h"),
        patent_number=patent.group(1) if patent else None,
    )


def _first(row: list[_Element], name: str) -> str:
    for element in row:
        if name in element.names:
            return element.text
    raise PublicRecordError(f"a work on the Google Scholar page has no {name}")


# --- What a patent page says ---


def _application_number(page: _Page, url: str) -> str:
    number = page.meta("citation_patent_application_number")
    if number is None:
        raise PublicRecordError(f"{url} names no patent application")
    return number.partition(":")[2]


def _grant_on(page: _Page, url: str) -> Grant | None:
    number = page.meta("citation_patent_number")
    issued = page.meta("DC.date", scheme="issue")
    if number is None or issued is None:
        return None
    return Grant(number=f"{int(digits(number)):,}", year=issued[:4], url=url)


def _grant_publication(page: _Page) -> str | None:
    """The document an application was granted as, from its list of events."""
    for element in page.elements:
        if granted := _GRANT_PUBLICATION.match(element.text):
            return granted.group(1)
    return None


# --- HTML ---


@dataclass(slots=True)
class _Element:
    """An element that has a class or an `itemprop`, with all the text in it."""

    names: frozenset[str]
    text: str = ""


class _Page(HTMLParser):
    """The named elements of a page, in its order, and its meta tags."""

    def __init__(self) -> None:
        super().__init__()
        self.elements: list[_Element] = []
        self._metas: list[dict[str, str | None]] = []
        self._open: list[tuple[str, _Element]] = []

    def meta(self, name: str, *, scheme: str | None = None) -> str | None:
        for tag in self._metas:
            if tag.get("name") == name and tag.get("scheme") == scheme:
                return tag.get("content")
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "meta":
            self._metas.append(attributes)
        if tag in _VOID_ELEMENTS:
            return
        names = f"{attributes.get('class') or ''} {attributes.get('itemprop') or ''}"
        element = _Element(frozenset(names.split()))
        self._open.append((tag, element))
        if element.names:
            self.elements.append(element)

    def handle_endtag(self, tag: str) -> None:
        if any(tag == opened for opened, _ in self._open):
            while self._open.pop()[0] != tag:
                pass

    def handle_data(self, data: str) -> None:
        for _, element in self._open:
            element.text += data


def _parse(content: bytes) -> _Page:
    declared = _CHARSET.search(content[:4096])
    page = _Page()
    try:
        page.feed(content.decode(declared[1].decode() if declared else "utf-8"))
    except (UnicodeDecodeError, LookupError) as exc:
        raise PublicRecordError(f"the page could not be decoded: {exc}") from exc
    page.close()
    for element in page.elements:
        element.text = " ".join(element.text.split())
    return page
