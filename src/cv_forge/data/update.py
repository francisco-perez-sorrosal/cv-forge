"""Bring the citation counts and patent statuses of the data up to date.

`plan_update` takes the text of `resume.yaml` and what the public record says,
and returns the new text. It edits single values in place, so comments, order
and line breaks stay as their author left them, and a review shows only what
changed. Sentences that state a count need no edit: they name the paper, and
`CvDataSnapshot.parse` writes the number in.

A paper is recognised by its title alone, and an application by its number. A
near match is reported and never applied: a wrong number on a CV is worse than
an old one.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import yaml

from cv_forge.data.local import RESUME_FILENAME
from cv_forge.data.public_record import (
    PatentRecord,
    PublicRecordError,
    ScholarWork,
    digits,
    read_patent,
)
from cv_forge.models.resume import Patent, PatentStatus, Publication, Resume

# A count typed into a sentence, which nothing keeps up to date.
_TYPED_COUNT = re.compile(r"\d[ \n]+citations?\b(?!\s*:)", re.IGNORECASE)
# A sentence that a grant may have made untrue.
_PENDING_PATENT = re.compile(
    r"\bpatents?\s+(?:applications?|filed|pending)\b", re.IGNORECASE
)


@dataclass(frozen=True, slots=True)
class Change:
    entry_id: str
    field: str
    old: str
    new: str


@dataclass(frozen=True, slots=True)
class DataUpdate:
    """`resume.yaml` as it should be, and what differs from what it was."""

    resume_text: str
    changes: tuple[Change, ...]
    # What the record could not settle: each needs a person.
    notes: tuple[str, ...]
    # Works on the Scholar profile that the data does not have.
    unlisted: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _Edit:
    start: int
    end: int
    text: str


def read_patent_records(resume: Resume) -> dict[str, PatentRecord]:
    """The record of every patent whose `url` names its Google Patents page."""
    records: dict[str, PatentRecord] = {}
    for patent in resume.patents:
        if not patent.url:
            continue
        record = read_patent(patent.url)
        if digits(patent.number) not in _numbers_of(record):
            raise PublicRecordError(
                f"{patent.url} is the page of {record.application_number}, "
                f"and {patent.id} is {patent.number}"
            )
        records[patent.id] = record
    return records


def plan_update(
    texts: Mapping[str, str],
    works: Sequence[ScholarWork],
    patents: Mapping[str, PatentRecord],
) -> DataUpdate:
    """The update of the resume among *texts*, the data files by name."""
    resume_text = texts[RESUME_FILENAME]
    resume = Resume.model_validate(yaml.safe_load(resume_text))
    notes: list[str] = []
    changes: list[Change] = []
    papers = [work for work in works if work.patent_number is None]

    for publication in resume.publications:
        count = _citations_of(publication, papers, notes)
        if count != publication.citations:
            changes.append(
                Change(
                    publication.id, "citations", str(publication.citations), str(count)
                )
            )
    for patent in resume.patents:
        if patent.id in patents:
            changes += _patent_changes(patent, patents[patent.id], notes)
        else:
            notes.append(f"{patent.id} has no url, so its status was not checked")

    notes += _lines_with(_TYPED_COUNT, texts, "has a typed count; name the paper")
    if any(change.new == PatentStatus.granted for change in changes):
        notes += _lines_with(_PENDING_PATENT, texts, "may predate the grant")
    updated = _apply(resume_text, _field_edits(resume_text, changes))
    _check(updated, changes)
    return DataUpdate(
        resume_text=updated,
        changes=tuple(changes),
        notes=tuple(notes),
        unlisted=_unlisted(resume, works, patents),
    )


# --- What changed ---


def _citations_of(
    publication: Publication, papers: Sequence[ScholarWork], notes: list[str]
) -> int:
    found = [
        paper.citations
        for paper in papers
        if _title_key(paper.title) == _title_key(publication.name)
    ]
    # Scholar can list a paper twice, with its citations on one of the lines.
    cited = [count for count in found if count]
    if len(cited) == 1:
        return cited[0]
    if cited:
        notes.append(f"{publication.id} has {len(cited)} cited lines on Scholar")
        return publication.citations
    if found:
        if publication.citations:
            notes.append(f"{publication.id} has lost all its citations on Scholar")
        return publication.citations
    nearest = difflib.get_close_matches(
        publication.name, [paper.title for paper in papers], n=1, cutoff=0.5
    )
    hint = f'; the nearest title there is "{nearest[0]}"' if nearest else ""
    notes.append(
        f"{publication.id} is not on the Scholar profile under its title{hint}"
    )
    return publication.citations


def _patent_changes(
    patent: Patent, record: PatentRecord, notes: list[str]
) -> list[Change]:
    if record.grant is None:
        if patent.status is PatentStatus.granted:
            notes.append(f"{patent.id} is granted here and not on {patent.url}")
        return []
    granted = {
        "number": (patent.number, record.grant.number),
        "date": (patent.date, record.grant.year),
        "status": (patent.status.value, PatentStatus.granted.value),
        "url": (patent.url, record.grant.url),
    }
    return [
        Change(patent.id, field, old, new)
        for field, (old, new) in granted.items()
        if old != new
    ]


def _unlisted(
    resume: Resume, works: Sequence[ScholarWork], patents: Mapping[str, PatentRecord]
) -> tuple[str, ...]:
    titles = {_title_key(publication.name) for publication in resume.publications}
    numbers = {digits(patent.number) for patent in resume.patents}
    numbers = numbers.union(*(_numbers_of(record) for record in patents.values()))
    return tuple(
        f"{work.title} ({work.patent_number or work.year or 'no year'})"
        for work in works
        if (
            digits(work.patent_number) not in numbers
            if work.patent_number
            else _title_key(work.title) not in titles
        )
    )


def _numbers_of(record: PatentRecord) -> set[str]:
    grant = {digits(record.grant.number)} if record.grant else set()
    return {digits(record.application_number)} | grant


def _title_key(title: str) -> str:
    """A title without its case and punctuation, which every index prints its way."""
    return " ".join(re.findall(r"\w+", title.casefold()))


# --- Editing the text ---


def _field_edits(text: str, changes: Sequence[Change]) -> list[_Edit]:
    document = yaml.compose(text)
    assert isinstance(document, yaml.MappingNode)  # it was read as a resume before
    entries = _entries_by_id(document)
    return [_field_edit(entries[change.entry_id], change) for change in changes]


def _entries_by_id(document: yaml.MappingNode) -> dict[str, yaml.MappingNode]:
    sections = {key.value: value for key, value in document.value}
    return {
        value.value: entry
        for section in ("publications", "patents")
        if section in sections
        for entry in sections[section].value
        for key, value in entry.value
        if key.value == "id"
    }


def _field_edit(entry: yaml.MappingNode, change: Change) -> _Edit:
    for key, value in entry.value:
        if key.value == change.field:
            quote = value.style or ""
            return _Edit(
                value.start_mark.index,
                value.end_mark.index,
                f"{quote}{change.new}{quote}",
            )
    # A paper just added may have no count yet: it gets a line before the last.
    last = entry.value[-1][0].start_mark
    return _Edit(
        last.index, last.index, f"{change.field}: {change.new}\n{' ' * last.column}"
    )


def _lines_with(
    pattern: re.Pattern[str], texts: Mapping[str, str], remark: str
) -> list[str]:
    return [
        f"{name} line {text.count('\n', 0, match.start()) + 1} {remark}: "
        f'"{" ".join(match[0].split())}"'
        for name, text in texts.items()
        for match in pattern.finditer(text)
    ]


def _apply(text: str, edits: Sequence[_Edit]) -> str:
    for edit in sorted(edits, key=lambda edit: edit.start, reverse=True):
        text = text[: edit.start] + edit.text + text[edit.end :]
    return text


def _check(resume_text: str, changes: Sequence[Change]) -> None:
    """The edited text still parses, and says what each change meant to say."""
    resume = Resume.model_validate(yaml.safe_load(resume_text))
    entries = {entry.id: entry for entry in (*resume.publications, *resume.patents)}
    for change in changes:
        value = getattr(entries[change.entry_id], change.field)
        if str(getattr(value, "value", value)) != change.new:
            raise RuntimeError(f"could not write {change.field} of {change.entry_id}")
