"""`cv`'s releases: what `release.json` says, and fetching what it lists.

Fields this version does not know are ignored, so `cv` can add to
`release.json`; a field that is missing or malformed is an error.
"""

from __future__ import annotations

import ssl
from collections.abc import Mapping
from datetime import datetime
from enum import StrEnum
from functools import cache

import certifi
import httpx2
from pydantic import BaseModel, ConfigDict, field_validator


class UnavailableReason(StrEnum):
    """Closed set of reasons a release artifact could not be fetched."""

    HTTP_ERROR = "http_error"
    TIMEOUT = "timeout"
    NO_RELEASE = "no_release"
    CHECKSUM_MISMATCH = "checksum_mismatch"
    TOO_LARGE = "too_large"


class AssetEntry(BaseModel):
    """One asset's metadata as recorded in `release.json`."""

    model_config = ConfigDict(populate_by_name=True, frozen=True, extra="ignore")

    name: str
    size: int
    sha256: str


class ReleaseManifest(BaseModel):
    """`release.json`: the tag, and what each asset must be."""

    model_config = ConfigDict(populate_by_name=True, frozen=True, extra="ignore")

    schema_version: int
    tag: str
    published_at: datetime
    cv_forge_version: str  # diagnostics only -- never a compatibility gate
    assets: Mapping[str, AssetEntry]

    @field_validator("assets", mode="before")
    @classmethod
    def _inject_asset_names(cls, value: object) -> object:
        """`release.json` keys each asset by filename; `AssetEntry.name` mirrors it."""
        if not isinstance(value, Mapping):
            return value
        return {name: {**entry, "name": name} for name, entry in value.items()}


class ArtifactUnavailable(BaseModel):
    """An asset could not be fetched: a value to answer with, not an exception.

    It names the address to download from, so whoever asked has a next step.
    `http_status` is there only when a server answered.
    """

    model_config = ConfigDict(populate_by_name=True, frozen=True, extra="ignore")

    name: str
    tag: str | None
    download_url: str
    reason: UnavailableReason
    http_status: int | None = None
    # What went wrong in the words of the library or the server, for `/healthz`
    # and the logs.
    detail: str | None = None


def format_unavailable(
    unavailable: ArtifactUnavailable, *, alternatives: str = ""
) -> str:
    """The one text a client gets: a tool error has no other field it reads."""
    release = f" for release {unavailable.tag}" if unavailable.tag else ""
    status = (
        f", http_status: {unavailable.http_status}" if unavailable.http_status else ""
    )
    message = (
        f"artifact_unavailable: {unavailable.name}{release} could not be fetched "
        f"(reason: {unavailable.reason}{status}). "
        f"Download directly: {unavailable.download_url}."
    )
    return f"{message} {alternatives}".rstrip()


RELEASE_MANIFEST_ASSET = "release.json"


@cache
def ca_context() -> ssl.SSLContext:
    """Certificates to verify against: the image on Wasmer Edge has no store of
    its own. `SSL_CERT_FILE` still wins when set, as it does in Python."""
    return ssl.create_default_context(cafile=certifi.where())


PDF_ASSET_NAME = "FranciscoPerezSorrosal_CV.pdf"
DEFAULT_CV_REPO = "francisco-perez-sorrosal/cv"
DEFAULT_RELEASES_URL = f"https://github.com/{DEFAULT_CV_REPO}/releases/latest"
DEFAULT_FETCH_TIMEOUT_SECONDS = 10.0


class GitHubReleaseFetcher:
    """Fetches from the fixed addresses of a release's assets.

    They are not API requests, so GitHub's limit on those does not count them.
    """

    def __init__(
        self,
        repo: str,
        *,
        tag: str | None = None,
        timeout: float = DEFAULT_FETCH_TIMEOUT_SECONDS,
    ) -> None:
        self._repo = repo
        self._tag = tag
        self._timeout = timeout

    def download_url(self, name: str) -> str:
        release = f"download/{self._tag}" if self._tag else "latest/download"
        return f"https://github.com/{self._repo}/releases/{release}/{name}"

    async def fetch_manifest(self) -> ReleaseManifest | ArtifactUnavailable:
        data = await self.fetch_asset(RELEASE_MANIFEST_ASSET)
        if isinstance(data, ArtifactUnavailable):
            return data
        try:
            return ReleaseManifest.model_validate_json(data)
        except ValueError as exc:
            return self._unavailable(
                RELEASE_MANIFEST_ASSET,
                UnavailableReason.HTTP_ERROR,
                f"malformed release.json: {str(exc).splitlines()[0][:200]}",
            )

    async def fetch_asset(self, name: str) -> bytes | ArtifactUnavailable:
        try:
            async with httpx2.AsyncClient(
                timeout=self._timeout, follow_redirects=True, verify=ca_context()
            ) as client:
                response = await client.get(self.download_url(name))
        except httpx2.HTTPError as exc:
            timed_out = isinstance(exc, httpx2.TimeoutException)
            reason = (
                UnavailableReason.TIMEOUT if timed_out else UnavailableReason.HTTP_ERROR
            )
            return self._unavailable(name, reason, f"{type(exc).__name__}: {exc}")
        status = response.status_code
        if status < 400:
            return response.content
        return self._unavailable(
            name,
            UnavailableReason.NO_RELEASE
            if status == 404
            else UnavailableReason.HTTP_ERROR,
            f"HTTP {status} from {response.url}",
            http_status=status,
        )

    def _unavailable(
        self,
        name: str,
        reason: UnavailableReason,
        detail: str,
        *,
        http_status: int | None = None,
    ) -> ArtifactUnavailable:
        return ArtifactUnavailable(
            name=name,
            tag=self._tag,
            download_url=self.download_url(name),
            reason=reason,
            http_status=http_status,
            detail=detail,
        )
