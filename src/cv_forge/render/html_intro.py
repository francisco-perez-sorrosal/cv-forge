"""What the page opens with: who this is, in facts and figures the data states.

Pure functions over the loaded data. Every line is chosen by a rule written
here and none is composed: the page says only what the data holds.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import PatentStatus, PersonalInfo, Resume, WorkEntry
from cv_forge.render.html_text import html_period
from cv_forge.render.html_timeline import (
    first_role,
    moment,
    release_day,
    year_of,
    years_span,
)

# The profile a reader is sent to when they want to get in touch.
CONTACT_NETWORK = "LinkedIn"
# Sentences of the summary the page opens with; the profile section has it whole.
LEDE_SENTENCES = 2

_SENTENCE = re.compile(r".*?[.!?](?=\s|$)", re.DOTALL)
_SPECIALTIES = re.compile(r"\bspeciali[sz]ing in ([^.;]+)", re.IGNORECASE)
_LIST_SEPARATOR = re.compile(r",\s*(?:and\s+)?|\s+and\s+")
_QUOTE_ATTRIBUTION = " -- "


# --- Opening lines ---


def sentences_of(text: str) -> list[str]:
    """The sentences of *text*, each with its closing mark; [] when none ends."""
    return [sentence.strip() for sentence in _SENTENCE.findall(text.strip())]


def lede(summary: str) -> str:
    """The first sentences of the summary, or all of it when it has no sentence end."""
    opening = sentences_of(summary)[:LEDE_SENTENCES]
    return " ".join(opening) or summary.strip()


def specialties(summary: str) -> tuple[str, ...]:
    """The fields the summary says its author specialises in, in its own words.

    Reads the list after 'specializing in' up to the end of the clause, and
    only starts each item with a capital. No such phrase, no specialties.
    """
    named = _SPECIALTIES.search(summary)
    if not named:
        return ()
    items = (item.strip() for item in _LIST_SEPARATOR.split(named.group(1)))
    return tuple(item[:1].upper() + item[1:] for item in items if item)


@dataclass(frozen=True)
class Quote:
    text: str
    author: str


def quote(written: str) -> Quote | None:
    """The quote and who said it, split where the data writes ' -- '."""
    text, separator, author = written.rpartition(_QUOTE_ATTRIBUTION)
    if separator and text.strip() and author.strip():
        return Quote(text.strip(), author.strip())
    return Quote(written.strip(), "") if written.strip() else None


# --- Facts ---


@dataclass(frozen=True)
class Fact:
    """One line of the facts list: a label, what it names, and where to read on."""

    label: str
    text: str
    detail: str = ""
    # An entry id on the page ('#' is added by the template) or a full address.
    entry_id: str = ""
    url: str = ""


def facts(store: ResumeStore, contact_stand_in: str) -> tuple[Fact, ...]:
    """Now, before, the first degree listed, where, and how to get in touch.

    *contact_stand_in* is what every format prints in place of the email
    address and phone number.
    """
    resume = store.resume
    current = latest_role(resume)
    lines = (
        _role_fact(store, current),
        _previous_employer_fact(store, current),
        _degree_fact(store),
        _place_fact(resume.personal_info),
        _contact_fact(resume.personal_info, contact_stand_in),
    )
    return tuple(line for line in lines if line)


def latest_role(resume: Resume) -> WorkEntry | None:
    """The role that started last; the data's order breaks a tie."""
    dated = [w for w in resume.work if moment(w.start_date) is not None]
    return max(dated, key=lambda w: moment(w.start_date), default=None)


def _role_fact(store: ResumeStore, role: WorkEntry | None) -> Fact | None:
    """The latest role: 'Now' while its end is open, 'Latest' once it has one."""
    if role is None:
        return None
    employer = store.institution_name(role.institution_id)
    return Fact(
        label="Latest" if role.end_date else "Now",
        text=role.position,
        detail=f"{employer} · {html_period(role)}",
        entry_id=role.id,
    )


@dataclass(frozen=True)
class EmployerSpan:
    """Every role held at one employer, earliest first."""

    name: str
    roles: tuple[WorkEntry, ...]

    @property
    def period(self) -> str:
        return years_span(self.roles)

    @property
    def titles(self) -> str:
        """The first title held and the last: 'Engineer to Principal Engineer'."""
        first, last = self.roles[0].position, self.roles[-1].position
        return first if first == last else f"{first} to {last}"


def employer_span(store: ResumeStore, institution_id: str) -> EmployerSpan:
    held = [
        w
        for w in store.resume.work
        if w.institution_id == institution_id and moment(w.start_date) is not None
    ]
    held.sort(key=lambda w: moment(w.start_date))
    return EmployerSpan(store.institution_name(institution_id), tuple(held))


def previous_employer(store: ResumeStore, current: WorkEntry | None):
    """The employer before the current one: where the next most recent role was."""
    if current is None:
        return None
    elsewhere = [
        w
        for w in store.resume.work
        if w.institution_id != current.institution_id
        and moment(w.start_date) is not None
    ]
    if not elsewhere:
        return None
    latest = max(elsewhere, key=lambda w: moment(w.start_date))
    return employer_span(store, latest.institution_id)


def _previous_employer_fact(
    store: ResumeStore, current: WorkEntry | None
) -> Fact | None:
    span = previous_employer(store, current)
    if span is None:
        return None
    return Fact(
        label="Before",
        text=span.name,
        detail=f"{span.period} · {span.titles}",
        entry_id=span.roles[-1].id,
    )


def _degree_fact(store: ResumeStore) -> Fact | None:
    """The degree the data lists first, under the name the data gives it."""
    if not store.resume.education:
        return None
    degree = store.resume.education[0]
    school = store.institution_name(degree.institution_id)
    return Fact(
        label=degree.study_type or "Degree",
        text=degree.area,
        detail=" · ".join(part for part in (school, html_period(degree)) if part),
        entry_id=degree.id,
    )


def _place_fact(info: PersonalInfo) -> Fact | None:
    place = ", ".join(
        part for part in (info.location.city, info.location.region) if part
    )
    return Fact(label="Based in", text=place) if place else None


def _contact_fact(info: PersonalInfo, stand_in: str) -> Fact | None:
    """The stand-in where an address would be, linked to where a reader can write."""
    link = contact_link(info)
    return Fact(label="Contact", text=stand_in, url=link) if link else None


def contact_link(info: PersonalInfo) -> str:
    """Address of the profile a reader can write to, or '' when the data has none.

    It does not depend on the data holding an email address or a phone number:
    neither is shown, and neither needs to be there.
    """
    return next((p.url for p in info.profiles if p.network == CONTACT_NETWORK), "")


# --- Key figures ---

PUBLICATIONS_ID = "publications"
PATENTS_ID = "patents"


@dataclass(frozen=True)
class KeyFigure:
    """A number the data gives without interpretation, and where it comes from."""

    value: str
    label: str
    entry_id: str


def key_figures(resume: Resume, release_tag: str | None) -> tuple[KeyFigure, ...]:
    """Citations, publications, patents and years in the field, each if the data has it."""
    figures = (
        _citations_figure(resume),
        _publications_figure(resume),
        _patents_figure(resume),
        _career_years_figure(resume, release_tag),
    )
    return tuple(figure for figure in figures if figure)


def _citations_figure(resume: Resume) -> KeyFigure | None:
    total = sum(publication.citations for publication in resume.publications)
    return KeyFigure(str(total), "citations", PUBLICATIONS_ID) if total else None


def _publications_figure(resume: Resume) -> KeyFigure | None:
    count = len(resume.publications)
    label = "publication" if count == 1 else "publications"
    return KeyFigure(str(count), label, PUBLICATIONS_ID) if count else None


def _patents_figure(resume: Resume) -> KeyFigure | None:
    if not resume.patents:
        return None
    return KeyFigure(str(len(resume.patents)), patents_noun(resume), PATENTS_ID)


def patents_noun(resume: Resume) -> str:
    """What the patents are, by their status: applications, granted, or both."""
    count = len(resume.patents)
    statuses = {patent.status for patent in resume.patents}
    if statuses == {PatentStatus.application}:
        return "patent application" if count == 1 else "patent applications"
    if statuses == {PatentStatus.granted}:
        return "patent granted" if count == 1 else "patents granted"
    return "patent" if count == 1 else "patents"


def _career_years_figure(resume: Resume, release_tag: str | None) -> KeyFigure | None:
    """Whole years from the first role to the release.

    Only a dated release tag says what year it is: the data records the past
    and the renderer reads no clock, so without one the figure is left out.
    """
    first = first_role(resume)
    released = release_day(release_tag)
    if first is None or released is None:
        return None
    years = released.year - year_of(first.start_date)
    if years <= 0:
        return None
    label = "year since the first role" if years == 1 else "years since the first role"
    return KeyFigure(str(years), label, first.id)
