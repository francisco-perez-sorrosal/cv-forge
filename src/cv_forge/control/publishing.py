"""Put an approved CV behind a link, keep the link up to date, take it down.

Only the person starts any of this. A link is written on the board before the
upload begins: whatever happens next, it can be found and withdrawn. An app is
replaced or deleted only when it can be no other than the one the link made.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Coroutine

from pydantic import ValidationError

from cv_forge.control.board import Board, Refused
from cv_forge.control.files import ApprovedCv
from cv_forge.control.links import (
    Link,
    LinkState,
    NotSeenYetError,
    Publisher,
    PublishingError,
    Site,
    Visibility,
    private_address,
    public_address,
)
from cv_forge.render.two_page.web import two_page_html

SECONDS_TO_CLOSE = 10
_log = logging.getLogger(__name__)


class Publishing:
    def __init__(self, board: Board, publisher: Publisher) -> None:
        self._board = board
        self._publisher = publisher
        self._tasks: set[asyncio.Task[None]] = set()
        self._settle_interrupted()

    def unavailable(self) -> str | None:
        return self._publisher.unavailable()

    async def publish(self, desk_id: str, visibility: Visibility, name: str) -> None:
        """Put the approved version behind a new link."""
        self._refuse_if_unavailable()
        revision, approved = self._approved(desk_id)
        if visibility is Visibility.PRIVATE:
            app, path = private_address()
        else:
            app, path = _chosen(name)
        try:
            taken = await self._publisher.is_taken(app)
        except PublishingError as error:
            raise Refused(str(error)) from error
        # The board is looked at last, with nothing awaited before the link is on
        # it: of two offers that want one name, the second is refused.
        if taken or self._is_held(app):
            raise Refused(f'You already have an app called "{app}". Choose another.')
        link = Link(app=app, visibility=visibility, path=path, revision=revision)
        self._board.save_link(desk_id, link)
        self._start(self._upload(desk_id, link, approved))

    def update(self, desk_id: str, app: str) -> None:
        """Serve the approved version at a link there already is."""
        self._refuse_if_unavailable()
        revision, approved = self._approved(desk_id)
        link = self._link(desk_id, app).model_copy(
            update={"revision": revision, "state": LinkState.UPLOADING, "trouble": ""}
        )
        self._board.save_link(desk_id, link)
        self._start(self._upload(desk_id, link, approved))

    async def withdraw(self, desk_id: str, app: str) -> None:
        link = self._link(desk_id, app)
        self._finish(desk_id, link, LinkState.WITHDRAWING)
        try:
            await self._refuse_a_stranger(link)
            await self._publisher.withdraw(link)
        except BaseException as error:
            # Whatever went wrong, the link can be withdrawn again.
            self._board.save_link(desk_id, link)
            if isinstance(error, PublishingError):
                raise Refused(f"The link is still up. {error}") from error
            raise
        self._finish(desk_id, link, LinkState.WITHDRAWN)

    async def close(self) -> None:
        """Give running uploads a moment. The next start settles the others."""
        if not self._tasks:
            return
        _log.warning("Waiting up to %s s for an upload to end.", SECONDS_TO_CLOSE)
        _, unfinished = await asyncio.wait(self._tasks, timeout=SECONDS_TO_CLOSE)
        for upload in unfinished:
            upload.cancel()
        await asyncio.gather(*unfinished, return_exceptions=True)

    def _approved(self, desk_id: str) -> tuple[int, ApprovedCv]:
        approval = self._board.desk(desk_id).approval
        found = approval and self._board.files.find(desk_id, approval.folder)
        if not approval or not found:
            raise Refused("Approve a version first: only that can be published.")
        return approval.revision, found

    def _link(self, desk_id: str, app: str) -> Link:
        link = self._board.desk(desk_id).link(app)
        if link is None or link.state is LinkState.WITHDRAWN:
            raise Refused("There is no such link.")
        if link.is_busy:
            raise Refused("This link is being changed. Wait until it is done.")
        return link

    def _refuse_if_unavailable(self) -> None:
        if why := self.unavailable():
            raise Refused(why)

    def _is_held(self, app: str) -> bool:
        links = (desk.link(app) for desk in self._board.desks())
        return any(link and link.state is not LinkState.WITHDRAWN for link in links)

    async def _refuse_a_stranger(self, link: Link) -> None:
        """Keep off an app that somebody else may have put under this name."""
        if not link.is_ours and await self._publisher.is_taken(link.app):
            raise PublishingError(
                f'There is an app called "{link.app}", and nothing here shows that '
                "this link made it. If it is this CV, delete it on wasmer.io first."
            )

    async def _upload(self, desk_id: str, link: Link, approved: ApprovedCv) -> None:
        try:
            await self._refuse_a_stranger(link)
            await self._publisher.publish(link, _site(link, approved))
        except NotSeenYetError as error:
            made = link.model_copy(update={"was_made": True})
            self._finish(desk_id, made, LinkState.FAILED, str(error))
        except PublishingError as error:
            self._finish(desk_id, link, LinkState.FAILED, str(error))
        except Exception as error:
            _log.exception("publishing %s failed", link.app)
            self._finish(desk_id, link, LinkState.FAILED, str(error))
        else:
            made = link.model_copy(update={"was_made": True})
            self._finish(desk_id, made, LinkState.LIVE)

    def _finish(
        self, desk_id: str, link: Link, state: LinkState, trouble: str = ""
    ) -> None:
        ended = link.model_copy(update={"state": state, "trouble": trouble})
        self._board.save_link(desk_id, ended)

    def _start(self, upload: Coroutine[None, None, None]) -> None:
        task = asyncio.create_task(upload)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _settle_interrupted(self) -> None:
        """No upload or withdrawal outlives the program: say where one was cut."""
        for desk in self._board.desks():
            for link in desk.links:
                if link.is_busy:
                    trouble = "The control center closed before this was done."
                    self._finish(desk.offer.id, link, LinkState.FAILED, trouble)


def _chosen(name: str) -> tuple[str, str]:
    try:
        return public_address(name)
    except ValidationError as error:
        raise Refused(
            "Give the page a name of 3 to 40 letters, digits or hyphens."
        ) from error


def _site(link: Link, approved: ApprovedCv) -> Site:
    content = approved.content
    printed = json.dumps(content, sort_keys=True) + link.app
    build = hashlib.sha256(printed.encode()).hexdigest()[:16]
    pdf_name = f"{approved.stem}.pdf"
    page = two_page_html(
        content,
        pdf_name=pdf_name,
        build=build,
        listed=link.visibility is Visibility.PUBLIC,
    )
    return Site(page, approved.pdf.read_bytes(), pdf_name, build)
