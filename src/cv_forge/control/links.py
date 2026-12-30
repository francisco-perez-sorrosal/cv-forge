"""Publish one tailored CV as its own small site on Wasmer Edge.

Each link is one app, so taking a link back deletes the app and nothing else.
An app's name can be seen by others; what it serves should not follow from it.
A private link therefore has a random name and keeps the CV under a second,
longer secret in the path: the app's own address answers 404.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import tempfile
from asyncio import create_subprocess_exec, sleep, timeout
from asyncio.subprocess import DEVNULL, PIPE
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Protocol

import httpx2
from pydantic import Field, TypeAdapter

from cv_forge.control.offer import Frozen

WASMER = "wasmer"
DEFAULT_OWNER = "francisco-perez-sorrosal"
DEPLOY_SECONDS = 300
LIVE_CHECKS = 12
SECONDS_BETWEEN_CHECKS = 5
_FONTS = Path(__file__).parent / "web" / "static" / "fonts"
_NAME_ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"

# The prefix keeps a link from ever deploying over the public site or the MCP
# server, whose apps have other names under the same owner.
AppName = Annotated[str, Field(pattern=r"^cv-[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$")]
_APP_NAME: TypeAdapter[str] = TypeAdapter(AppName)


class Visibility(StrEnum):
    PRIVATE = "private"
    PUBLIC = "public"


class LinkState(StrEnum):
    UPLOADING = "uploading"
    LIVE = "live"
    # It may or may not be up: the person tries again or withdraws it.
    FAILED = "failed"
    WITHDRAWING = "withdrawing"
    WITHDRAWN = "withdrawn"


class Link(Frozen):
    """A CV somebody can open. Withdrawn links stay on record."""

    app: AppName
    visibility: Visibility
    # The directory that holds the CV: '' at the app's own address.
    path: str = ""
    revision: int
    state: LinkState = LinkState.UPLOADING
    trouble: str = ""
    # Whether an upload under this name ever went through.
    was_made: bool = False

    @property
    def is_busy(self) -> bool:
        return self.state in (LinkState.UPLOADING, LinkState.WITHDRAWING)

    @property
    def is_ours(self) -> bool:
        """Whether an app of this name can only be the one this link made.

        Nobody else draws the random name of a private link. A public name is
        free for others until an upload has gone through.
        """
        return self.was_made or self.visibility is Visibility.PRIVATE

    @property
    def url(self) -> str:
        return f"https://{self.app}.wasmer.app/{self.path and f'{self.path}/'}"


@dataclass(frozen=True, slots=True)
class Site:
    """What a link serves."""

    page: str
    pdf: bytes
    pdf_name: str
    build: str


class PublishingError(RuntimeError):
    """Why the link is not up, or still is, in words for the person."""


class NotSeenYetError(PublishingError):
    """The site was accepted, but its address does not show it yet."""


class Publisher(Protocol):
    def unavailable(self) -> str | None:
        """Why nothing can be published from here, or None."""

    async def is_taken(self, app: str) -> bool:
        """Whether an app has this name, and publishing would replace it."""
        ...

    async def publish(self, link: Link, site: Site) -> None:
        """Put the site up, or raise `PublishingError`.

        `NotSeenYetError` says that the app is there all the same.
        """

    async def withdraw(self, link: Link) -> None:
        """Take the site down for good, or raise `PublishingError`."""


def private_address() -> tuple[str, str]:
    """An app name that says nothing and a path nobody can guess."""
    name = "".join(secrets.choice(_NAME_ALPHABET) for _ in range(12))
    return f"cv-{name}", secrets.token_urlsafe(18).replace("_", "-")


def public_address(wanted: str) -> tuple[str, str]:
    """The app name for the words the person typed. Raises `ValueError`."""
    words = "".join(c if c.isascii() and c.isalnum() else "-" for c in wanted.lower())
    name = "-".join(filter(None, words.split("-"))).removeprefix("cv-")
    return _APP_NAME.validate_python(f"cv-{name}"), ""


class WasmerPublisher:
    """Deploys with the `wasmer` program and checks what the world then sees."""

    def __init__(self, *, owner: str = DEFAULT_OWNER, token: str | None = None) -> None:
        self._owner = owner
        self._token = token

    def unavailable(self) -> str | None:
        if shutil.which(WASMER) is None:
            return "The wasmer program is not installed."
        return None

    async def is_taken(self, app: str) -> bool:
        try:
            await self._wasmer("app", "get", f"{self._owner}/{app}", "--format", "json")
        except PublishingError as error:
            # Any other failure must not pass for a free name.
            if self._no_such_app(app) in str(error).lower():
                return False
            raise
        return True

    async def publish(self, link: Link, site: Site) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            stage = Path(scratch)
            write_site(stage, link, site, self._owner)
            await self._wasmer(
                "deploy", "--non-interactive", "--no-persist-id", "--dir", str(stage)
            )
        await self._see_it_live(link, site)

    async def withdraw(self, link: Link) -> None:
        try:
            await self._wasmer(
                "app", "delete", "--non-interactive", f"{self._owner}/{link.app}"
            )
        except PublishingError as error:
            # An upload that failed early left nothing to take down.
            if await self.is_taken(link.app):
                raise PublishingError(str(error)) from error

    def _no_such_app(self, app: str) -> str:
        """What `wasmer app get` says, word for word: "not found" alone may be
        about a host, a user or a file, and would pass a taken name as free.
        """
        return f"could not find app '{self._owner}/{app}'"

    async def _see_it_live(self, link: Link, site: Site) -> None:
        async with httpx2.AsyncClient(timeout=10, follow_redirects=False) as client:
            for _ in range(LIVE_CHECKS):
                try:
                    answer = await client.get(link.url)
                except httpx2.HTTPError:
                    pass
                else:
                    if answer.status_code == 200 and site.build in answer.text:
                        return
                await sleep(SECONDS_BETWEEN_CHECKS)
        raise NotSeenYetError(
            f"Wasmer took the site, but {link.url} does not show it yet. "
            "Try the link in a minute, or withdraw it."
        )

    async def _wasmer(self, *command: str) -> str:
        environment = dict(os.environ)
        if self._token:
            environment["WASMER_TOKEN"] = self._token
        process = await create_subprocess_exec(
            WASMER, *command, stdin=DEVNULL, stdout=PIPE, stderr=PIPE, env=environment
        )
        try:
            async with timeout(DEPLOY_SECONDS):
                output, errors = await process.communicate()
        except TimeoutError as error:
            raise PublishingError("Wasmer did not answer in five minutes.") from error
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
        if process.returncode != 0:
            raise PublishingError(self._without_token(errors.decode(errors="replace")))
        return output.decode(errors="replace")

    def _without_token(self, text: str) -> str:
        """The end of what the program said, with no credential in it."""
        said = text.replace(self._token, "…") if self._token else text
        return said.strip()[-600:] or "Wasmer failed without saying why."


# --- The site's files ---


def write_site(stage: Path, link: Link, site: Site, owner: str) -> None:
    """Everything `wasmer deploy` reads, in the empty directory *stage*."""
    home = stage / "public" / link.path
    home.mkdir(parents=True)
    (home / "index.html").write_text(site.page, encoding="utf-8")
    (home / site.pdf_name).write_bytes(site.pdf)
    fonts = home / "fonts"
    fonts.mkdir()
    for font in _FONTS.iterdir():
        shutil.copyfile(font, fonts / font.name)
    settings = stage / "settings"
    settings.mkdir()
    (settings / "config.toml").write_text(_server_settings(link), encoding="utf-8")
    (stage / "wasmer.toml").write_text(_PACKAGE, encoding="utf-8")
    # YAML reads JSON, and JSON needs no quoting rules of its own here.
    manifest = {
        "kind": "wasmer.io/App.v0",
        "name": link.app,
        "owner": owner,
        "package": ".",
    }
    (stage / "app.yaml").write_text(json.dumps(manifest), encoding="utf-8")


# A deployed directory becomes a package in Wasmer's registry. `private` keeps
# its files, the CV among them, from anybody but the owner.
_PACKAGE = """\
[package]
private = true

[dependencies]
"wasmer/static-web-server" = "1"

[fs]
"/public" = "public"
"/settings" = "settings"

[[command]]
name = "script"
module = "wasmer/static-web-server:webserver"
runner = "https://webc.org/runner/wasi"

[command.annotations.wasi]
main-args = ["-w", "/settings/config.toml"]
"""


def _server_settings(link: Link) -> str:
    headers = {
        "Cache-Control": "no-cache",
        "Content-Security-Policy": (
            "default-src 'none'; style-src 'unsafe-inline'; font-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
        ),
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
    }
    if link.visibility is Visibility.PRIVATE:
        # Asked in a header too: the PDF has no page to say it in.
        headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    listed = ", ".join(
        f"{name} = {json.dumps(value)}" for name, value in headers.items()
    )
    return f"""\
[general]
host = "::"
port = 8080
root = "/public"
log-level = "error"
compression = true
directory-listing = false
redirect-trailing-slash = true

[advanced]
[[advanced.headers]]
source = "**/*"
headers = {{ {listed} }}
"""
