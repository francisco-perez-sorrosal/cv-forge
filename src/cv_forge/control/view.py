"""What the page shows, as plain data: the only thing the browser is given.

The browser holds no rules. Whether something can be done, what is missing and
what changed is decided here, so the page cannot disagree with the board.
"""

from __future__ import annotations

from enum import StrEnum
from itertools import groupby
from typing import Any

from cv_forge.control.board import Board
from cv_forge.control.catalogue import Role, Statement
from cv_forge.control.conversation import Changed, Message
from cv_forge.control.exhibits import Exhibits
from cv_forge.control.finder.finder import Finder
from cv_forge.control.finder.view import waiting_for_you
from cv_forge.control.links import Link, LinkState
from cv_forge.control.match import figure
from cv_forge.control.match_view import ask_view, source_view, works_view
from cv_forge.control.offer import Coverage, Requirement
from cv_forge.control.press import Outcome, Proof
from cv_forge.control.publishing import Publishing
from cv_forge.control.store import Desk
from cv_forge.control.tailored import (
    TailoredCv,
    difference,
    missing_roles,
    prints,
)
from cv_forge.control.turns import Turn, Turns
from cv_forge.typeset.two_page import SCALES, Layout, missing_program

type Json = dict[str, Any]


class Stage(StrEnum):
    """Where an offer stands: the one question the cover answers."""

    READING = "reading"
    TAILORING = "tailoring"
    APPROVED = "approved"
    APPLIED = "applied"
    ARCHIVED = "archived"


def stage_of(desk: Desk) -> Stage:
    if desk.archived_at:
        return Stage.ARCHIVED
    if desk.applied_at:
        return Stage.APPLIED
    if desk.approval:
        return Stage.APPROVED
    return Stage.TAILORING if desk.requirements else Stage.READING


# --- All offers ---


def overview_view(board: Board, turns: Turns, finder: Finder) -> Json:
    return {
        "offers": [_offer_line(desk, board, turns) for desk in board.desks()],
        "to_decide": waiting_for_you(finder),
        "being_read": finder.reader.under_way,
    }


def _offer_line(desk: Desk, board: Board, turns: Turns) -> Json:
    return {
        "id": desk.offer.id,
        "name": desk.offer.name,
        "company": desk.offer.company,
        "title": desk.offer.title,
        "place": desk.offer.place,
        "url": desk.offer.url,
        "stage": stage_of(desk),
        "working": turns.running(desk.offer.id) is not None,
        "drafted": desk.current > 1,
        "links": [_link(link) for link in _not_withdrawn(desk)],
        "approved_at": desk.approval and desk.approval.at.isoformat(),
        "applied_at": desk.applied_at and desk.applied_at.isoformat(),
        "changed_since_approval": _moved_on(desk),
    }


# --- The CV data, sent once ---


def catalogue_view(board: Board) -> Json:
    catalogue = board.catalogue
    offered = [s for s in catalogue.statements.values() if not s.unlabelled]
    return {
        "person": catalogue.resume.personal_info.name,
        "roles": {
            role.id: {
                "title": role.title,
                "employer": role.employer,
                "years": role.years,
            }
            for role in catalogue.roles.values()
        },
        "statements": [
            {"id": s.id, "text": s.text, "entry": s.entry, "role": s.role}
            for s in offered
        ],
        "layouts": {layout.value: missing_program(layout) for layout in Layout},
    }


# --- One offer ---


def desk_view(board: Board, turns: Turns, publishing: Publishing, desk_id: str) -> Json:
    desk = board.desk(desk_id)
    cv = board.cv(desk_id)
    outcome = board.peek_proof(cv)
    return {
        **_offer_line(desk, board, turns),
        "text": desk.offer.text,
        "requirements": _requirements(desk, cv, board),
        "figure": figure(desk.requirements, board.catalogue),
        "works": works_view(desk.requirements, Exhibits(board.catalogue)),
        "cv": _cv(desk, cv, board),
        "proof": _proof(outcome),
        "timeline": _timeline(desk, board),
        "can_undo": board.revision(desk_id, desk.current).parent is not None,
        "can_redo": bool(desk.undone),
        "finish": _finish(desk, cv, outcome, board, publishing),
    }


def turn_view(turn: Turn | None) -> Json | None:
    return turn and {"doing": turn.doing, "text": turn.text}


def _requirements(desk: Desk, cv: TailoredCv, board: Board) -> list[Json]:
    catalogue = board.catalogue
    exhibits = Exhibits(catalogue)
    return [
        {
            **ask_view(requirement, catalogue, exhibits),
            "decisive": requirement.quote in desk.decisive,
            "settled": requirement.quote in desk.settled,
            "needs_you": _is_exposed(requirement, desk)
            and requirement.quote not in desk.settled,
            # Whether the CV as it is now says any of what answers this.
            "printed": any(prints(cv, i, catalogue) for i in requirement.evidence),
        }
        for requirement in desk.requirements
    ]


def _is_exposed(requirement: Requirement, desk: Desk) -> bool:
    """A gap, or a point that decides the job and is only partly covered."""
    if requirement.coverage is Coverage.PARTLY:
        return requirement.quote in desk.decisive
    return requirement.coverage is Coverage.NO


def _cv(desk: Desk, cv: TailoredCv, board: Board) -> Json:
    catalogue = board.catalogue
    exhibits = Exhibits(catalogue)
    unvouched = set(board.unvouched(desk, cv))
    return {
        "revision": desk.current,
        "layout": cv.layout,
        "picks": cv.picks,
        "jobs": _jobs(cv, board),
        "gone": [pick for pick in cv.picks if pick not in catalogue.statements],
        "summary": [
            {
                "text": sentence.text,
                "cites": sentence.cites,
                "sources": [
                    source_view(i, catalogue, exhibits) for i in sentence.cites
                ],
                "waits": sentence.text in unvouched,
            }
            for sentence in cv.summary
        ],
        "skills": [line.model_dump() for line in cv.skills],
        "patents": [catalogue.patents.get(i, i) for i in cv.patents],
        "publications": [catalogue.papers.get(i, i) for i in cv.publications],
        "education": [catalogue.degrees.get(i, i) for i in cv.education],
        "missing": missing_roles(cv, catalogue),
    }


def _jobs(cv: TailoredCv, board: Board) -> list[Json]:
    """The picks under their jobs, in the order they print."""
    catalogue = board.catalogue
    picked = [catalogue.statements[i] for i in cv.picks if i in catalogue.statements]
    picked.sort(key=lambda statement: catalogue.role_order[statement.role])
    return [
        {
            "role": role,
            "by_project": catalogue.roles[role].by_project,
            "statements": [
                {
                    "id": s.id,
                    "text": s.text,
                    "entry": s.entry,
                    "why": cv.reasons.get(s.id, ""),
                }
                for s in _as_printed(list(told), catalogue.roles[role])
            ],
        }
        for role, told in groupby(picked, key=lambda statement: statement.role)
    ]


def _as_printed(told: list[Statement], role: Role) -> list[Statement]:
    """A job told by project prints what it says of each project together."""
    if not role.by_project:
        return told
    projects = list(dict.fromkeys(statement.source for statement in told))
    return sorted(told, key=lambda statement: projects.index(statement.source))


def _proof(outcome: Outcome | None) -> Json | None:
    if outcome is None:
        return None
    if not isinstance(outcome, Proof):
        return {"trouble": outcome.reason, "too_long": outcome.too_long}
    made = outcome.typeset
    largest, smallest = SCALES[0], SCALES[-1]
    return {
        "digest": outcome.digest,
        "pages": len(made.pages),
        "type_size": made.type_size,
        # How much of the room between the largest and the smallest type is used.
        "fullness": round((largest - made.scale) / (largest - smallest), 2),
    }


# --- The conversation ---


def _timeline(desk: Desk, board: Board) -> list[Json]:
    lineage = board.lineage(desk)
    return [
        {**message.model_dump(mode="json"), **_told(message, desk, board, lineage)}
        for message in board.messages(desk.offer.id)
    ]


def _told(message: Message, desk: Desk, board: Board, lineage: frozenset[int]) -> Json:
    if isinstance(message, Changed):
        return _change(message, desk, board, lineage)
    about = getattr(message, "about", None)
    return {"about": about and board.catalogue.saying(about)}


def _change(change: Changed, desk: Desk, board: Board, lineage: frozenset[int]) -> Json:
    after = board.revision(desk.offer.id, change.revision)
    if after.parent is None:
        return {}
    before = board.revision(desk.offer.id, after.parent)
    found = difference(before.cv, after.cv)

    def words(ids: tuple[str, ...]) -> list[str]:
        return [board.catalogue.saying(i) or "" for i in ids]

    return {
        "added": words(found.added),
        "dropped": words(found.dropped),
        "reordered": found.reordered,
        "summary": found.summary,
        "details": found.details,
        "undone": change.revision not in lineage,
        "current": change.revision == desk.current,
    }


# --- The last step ---


def _finish(
    desk: Desk,
    cv: TailoredCv,
    outcome: Outcome | None,
    board: Board,
    publishing: Publishing,
) -> Json:
    waiting = len(board.unvouched(desk, cv))
    approved = desk.approval
    kept = approved and board.files.find(desk.offer.id, approved.folder)
    return {
        "waiting": waiting,
        "can_approve": not waiting and isinstance(outcome, Proof),
        "approved": kept
        and {
            "folder": approved.folder,
            "is_current": approved.revision == desk.current,
            "stem": kept.stem,
        },
        # Only when the company got another version than the one approved now.
        "sent": desk.sent.folder if desk.sent and desk.sent != approved else None,
        "links": [
            {
                **_link(link),
                "is_current": approved and link.revision == approved.revision,
            }
            for link in _not_withdrawn(desk)
        ],
        "cannot_publish": publishing.unavailable(),
        "exposed": [r.quote for r in desk.requirements if _is_exposed(r, desk)],
    }


def _not_withdrawn(desk: Desk) -> list[Link]:
    """Links that are up, or may be."""
    return [link for link in desk.links if link.state is not LinkState.WITHDRAWN]


def _link(link: Link) -> Json:
    return {
        "app": link.app,
        "url": link.url,
        "visibility": link.visibility,
        "state": link.state,
        "trouble": link.trouble,
    }


def _moved_on(desk: Desk) -> bool:
    return desk.approval is not None and desk.approval.revision != desk.current
