"""Typeset tailored CVs off the main thread, once for each content.

A proof is named by a digest of what it prints, so two versions with the same
words share one and a page's address never changes its picture.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

from cv_forge.typeset.two_page import (
    Content,
    DoesNotFitError,
    Layout,
    Typeset,
    TypesettingError,
    typeset_two_page,
)

KEPT = 48
AT_ONCE = 2
_log = logging.getLogger(__name__)

type Outcome = Proof | Unprintable


@dataclass(frozen=True, slots=True)
class Proof:
    """The CV as it prints."""

    digest: str
    typeset: Typeset


@dataclass(frozen=True, slots=True)
class Unprintable:
    """Why there is no proof, in words for the person and the agent."""

    reason: str
    too_long: bool = False


class Press:
    def __init__(self, when_made: Callable[[], None]) -> None:
        self._when_made = when_made
        self._proofs: OrderedDict[str, asyncio.Task[Outcome]] = OrderedDict()
        self._slots = asyncio.Semaphore(AT_ONCE)

    def peek(self, content: Content, layout: Layout) -> Outcome | None:
        """The proof if it is made. If it was never tried, this starts it."""
        making = self._task(content, layout)
        return making.result() if making.done() else None

    async def proof(self, content: Content, layout: Layout) -> Outcome:
        """The proof, tried again if it last failed by no fault of the CV."""
        making = self._task(content, layout)
        if making.done() and _was_no_fault_of_the_cv(making.result()):
            del self._proofs[_digest(content, layout)]
            making = self._task(content, layout)
        # Shielded: one reader who leaves must not take the proof from another.
        return await asyncio.shield(making)

    def page(self, digest: str, number: int) -> bytes | None:
        """The picture of a page of a proof made before."""
        making = self._proofs.get(digest)
        proof = making.result() if making and making.done() else None
        if not isinstance(proof, Proof):
            return None
        pages = proof.typeset.pages
        return pages[number - 1] if 1 <= number <= len(pages) else None

    def _task(self, content: Content, layout: Layout) -> asyncio.Task[Outcome]:
        digest = _digest(content, layout)
        making = self._proofs.get(digest)
        if making is None:
            making = asyncio.create_task(self._typeset(digest, content, layout))
            making.add_done_callback(lambda _: self._when_made())
            self._proofs[digest] = making
        self._proofs.move_to_end(digest)
        self._forget_the_oldest()
        return making

    async def _typeset(self, digest: str, content: Content, layout: Layout) -> Outcome:
        async with self._slots:
            try:
                made = await asyncio.to_thread(typeset_two_page, content, layout)
            except DoesNotFitError:
                return Unprintable(
                    "It takes more than two pages, even at the smallest type.",
                    too_long=True,
                )
            except TypesettingError as error:
                return Unprintable(str(error))
            except Exception as error:
                # A full disk, say. Left in the task, it would be raised at every
                # look at this CV, and trying again would never run.
                _log.exception("typesetting failed")
                return Unprintable(f"The pages could not be made: {error}")
        return Proof(digest, made)

    def _forget_the_oldest(self) -> None:
        for digest in list(self._proofs):
            if len(self._proofs) <= KEPT:
                return
            if self._proofs[digest].done():
                del self._proofs[digest]


def _was_no_fault_of_the_cv(outcome: Outcome) -> bool:
    return isinstance(outcome, Unprintable) and not outcome.too_long


def _digest(content: Content, layout: Layout) -> str:
    printed = json.dumps([layout, content], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(printed.encode()).hexdigest()[:16]
