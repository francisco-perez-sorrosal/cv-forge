"""Where an offer comes from, in words for the person.

Worked out each time from what is kept of the offer, so that a site that gets
a name here has it for the offers of last month as well.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from cv_forge.control.finder.posting import Posting
from cv_forge.control.finder.sources import Vendor, vendor_at

# By the end of the host's name. The first that fits counts.
_SITES = {
    "news.ycombinator.com": "Hacker News",
    "ycombinator.com": "Y Combinator",
    "workatastartup.com": "Y Combinator",
    "linkedin.com": "LinkedIn",
    "lnkd.in": "LinkedIn",
    "indeed.com": "Indeed",
    "glassdoor.com": "Glassdoor",
    "wellfound.com": "Wellfound",
    "builtin.com": "Built In",
    "ziprecruiter.com": "ZipRecruiter",
    "welcometothejungle.com": "Welcome to the Jungle",
}
_LINK = re.compile(r"(https?://)?[\w-]+(\.[\w-]+)+(:\d+)?([/?#]\S*)?", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Origin:
    # For a list: "Company board", "LinkedIn", "A recruiter".
    label: str
    # For the offer itself.
    words: str


def origin_of(posting: Posting) -> Origin:
    if not posting.is_brought:
        return _board(posting.company, Vendor(posting.source.partition(":")[0]))
    if posting.heard:
        return Origin(posting.heard, f"Heard of from: {posting.heard}")
    return origin_at(posting.url, posting.company)


def origin_at(link: str, company: str) -> Origin:
    """Where an offer the person brought was, as far as its link tells."""
    host = _host(link)
    if not host:
        return Origin("Added by you", "Added by you, without a link")
    if vendor := vendor_at(host):
        return _board(company, vendor)
    known = (name for end, name in _SITES.items() if f".{host}".endswith(f".{end}"))
    site = next(known, host)
    return Origin(site, f"From {site}, added by you")


def _host(link: str) -> str:
    try:
        return (urlsplit(link).hostname or "").removeprefix("www.")
    except ValueError:
        return ""


def _board(company: str, vendor: Vendor) -> Origin:
    whose = f"{company}’s" if company else "the company’s"
    return Origin("Company board", f"From {whose} own job board, on {vendor.title()}")


def link_in(words: str) -> str:
    """The web address *words* are, with its scheme, or '' if they are none."""
    found = _LINK.fullmatch(words)
    if found is None:
        return ""
    if found[1]:
        return words
    # "a.b" may be a word. An address without its scheme shows itself otherwise.
    is_address = found[4] or words.lower().startswith("www.")
    return f"https://{words}" if is_address else ""
