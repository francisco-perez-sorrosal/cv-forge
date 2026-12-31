"""CvDataProvider: the data being served, kept up to date with `cv`'s releases.

It is the one mutable thing in the data layer, and it always has data: it is
built with a snapshot, and a refresh parses what it fetched into a new
snapshot before it lets go of the old one. A release that cannot be read
leaves the data as it was. A provider without a fetcher never refreshes.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

import anyio
from loguru import logger

from cv_forge.data.local import RESUME_FILENAME, SEMANTICS_FILENAME
from cv_forge.data.release import (
    DEFAULT_RELEASES_URL,
    PDF_ASSET_NAME,
    ArtifactUnavailable,
    AssetEntry,
    ReleaseManifest,
    UnavailableReason,
)
from cv_forge.data.snapshot import (
    BakedSnapshot,
    CvDataSnapshot,
    LocalDir,
    ReleaseAssets,
)
from cv_forge.data.store import ResumeStore

DEFAULT_REFRESH_INTERVAL_SECONDS = 900.0
# No asset of a release comes near this; a larger one is corrupted.
DEFAULT_MAX_ASSET_BYTES = 8 * 1024 * 1024


class ReleaseFetcher(Protocol):
    """Where releases come from: GitHub, or a stand-in for it in the tests.

    What can be expected to fail is returned, not raised. The bytes of an
    asset are as they came: the provider, which has the manifest, checks them.
    """

    async def fetch_manifest(self) -> ReleaseManifest | ArtifactUnavailable: ...
    async def fetch_asset(self, name: str) -> bytes | ArtifactUnavailable: ...


@dataclass(frozen=True, slots=True)
class Pinned:
    """The data comes from a local directory and is never refreshed."""


@dataclass(frozen=True, slots=True)
class Fresh:
    """The data is that of the latest release."""

    last_success_at: datetime
    tag: str | None


@dataclass(frozen=True, slots=True)
class Stale:
    """The last refresh failed, or none has run yet."""

    last_success_at: datetime | None
    last_error: str
    consecutive_failures: int


type RefreshState = Pinned | Fresh | Stale


@dataclass(frozen=True, slots=True)
class Unchanged:
    """There is no newer release."""

    tag: str | None


@dataclass(frozen=True, slots=True)
class Updated:
    """The data of a release took the place of what was served."""

    tag: str


@dataclass(frozen=True, slots=True)
class Failed:
    """The data is what it was before."""

    reason: str


type RefreshOutcome = Unchanged | Updated | Failed


@dataclass(frozen=True, slots=True)
class _CachedPdf:
    release_tag: str | None
    body: bytes


class CvDataProvider:
    def __init__(
        self,
        initial: CvDataSnapshot,
        fetcher: ReleaseFetcher | None,
        interval: float = DEFAULT_REFRESH_INTERVAL_SECONDS,
        max_asset_bytes: int = DEFAULT_MAX_ASSET_BYTES,
    ) -> None:
        self._fetcher = fetcher
        self._interval = interval
        self._max_asset_bytes = max_asset_bytes
        self._state = _initial_state(initial, fetcher)
        self._pdf: _CachedPdf | None = None
        self._serve(initial)

    @property
    def snapshot(self) -> CvDataSnapshot:
        return self._snapshot

    @property
    def store(self) -> ResumeStore:
        """The snapshot's data, ready to be queried."""
        return self._store

    @property
    def state(self) -> RefreshState:
        return self._state

    @property
    def current_tag(self) -> str | None:
        """The release the data is of, when it is known."""
        match self._snapshot.origin:
            case ReleaseAssets(tag=tag) | BakedSnapshot(tag=tag):
                return tag
            case LocalDir():
                return None

    # --- Refresh ---

    async def run_refresh_loop(self, stop: anyio.Event) -> None:
        """Refresh once per interval until `stop` is set."""
        if self._fetcher is None:
            return
        while not stop.is_set():
            await self.refresh_once()
            with anyio.move_on_after(self._interval):
                await stop.wait()

    async def refresh_once(self) -> RefreshOutcome:
        """Serve the latest release, if it is not what is served already.

        Data baked into the image is replaced even when its tag is the latest,
        so that `/healthz` then names the release it was read from. Never
        raises: whatever goes wrong costs freshness, not availability.
        """
        if self._fetcher is None:
            return Unchanged(tag=self.current_tag)
        try:
            manifest = await self._fetcher.fetch_manifest()
            if isinstance(manifest, ArtifactUnavailable):
                detail = f" ({manifest.detail})" if manifest.detail else ""
                return self._fail(f"release.json: {manifest.reason}{detail}")
            snapshot = None
            if not self._is_serving(manifest):
                snapshot = await self._fetch_and_parse(self._fetcher, manifest)
        except Exception as exc:
            logger.exception("CvDataProvider refresh failed with an unexpected error")
            return self._fail(str(exc))

        # No `await` from here on: a request never sees the new data with the
        # old state.
        if snapshot is not None:
            self._serve(snapshot)
        self._enter(Fresh(last_success_at=datetime.now(UTC), tag=manifest.tag))
        return Updated(manifest.tag) if snapshot else Unchanged(manifest.tag)

    def _is_serving(self, release: ReleaseManifest) -> bool:
        origin = self._snapshot.origin
        return isinstance(origin, ReleaseAssets) and origin.tag == release.tag

    def _serve(self, snapshot: CvDataSnapshot) -> None:
        store = ResumeStore(snapshot.resume, snapshot.semantics)
        self._snapshot, self._store = snapshot, store

    async def _fetch_and_parse(
        self, fetcher: ReleaseFetcher, manifest: ReleaseManifest
    ) -> CvDataSnapshot:
        resume = manifest.assets.get(RESUME_FILENAME)
        if resume is None:
            raise ValueError(f"{RESUME_FILENAME}: missing from release.json assets")
        semantics = manifest.assets.get(SEMANTICS_FILENAME)
        return CvDataSnapshot.parse(
            await self._fetch_verified(fetcher, resume),
            await self._fetch_verified(fetcher, semantics) if semantics else None,
            ReleaseAssets(tag=manifest.tag, published_at=manifest.published_at),
        )

    async def _fetch_verified(
        self, fetcher: ReleaseFetcher, asset: AssetEntry
    ) -> bytes:
        """The asset's bytes, which are what the manifest says they are."""
        data = await fetcher.fetch_asset(asset.name)
        if isinstance(data, ArtifactUnavailable):
            raise ValueError(f"{asset.name}: {data.reason}")
        limit = min(asset.size, self._max_asset_bytes)
        if len(data) > limit:
            raise ValueError(
                f"{asset.name}: {UnavailableReason.TOO_LARGE} "
                f"({len(data)} bytes > {limit})"
            )
        if hashlib.sha256(data).hexdigest() != asset.sha256:
            raise ValueError(f"{asset.name}: {UnavailableReason.CHECKSUM_MISMATCH}")
        return data

    def _fail(self, reason: str) -> Failed:
        before = self._state
        failures = before.consecutive_failures if isinstance(before, Stale) else 0
        last_success_at = None if isinstance(before, Pinned) else before.last_success_at
        if failures == 0:
            logger.warning(f"CvDataProvider refresh failed: {reason}")
        self._enter(Stale(last_success_at, reason, failures + 1))
        return Failed(reason)

    def _enter(self, state: RefreshState) -> None:
        """Take a new state, and log a change of its kind.

        A release that cannot be reached for days is one line in the log, not
        one for each try.
        """
        if type(state) is not type(self._state):
            log = logger.warning if isinstance(state, Stale) else logger.info
            log(f"CvDataProvider refresh state: {self._state} -> {state}")
        self._state = state

    # --- The PDF ---

    async def fetch_pdf(self) -> bytes | ArtifactUnavailable:
        """The PDF of the release being served, fetched when first asked for."""
        tag = self.current_tag
        if self._fetcher is None:
            return _no_pdf(tag, UnavailableReason.NO_RELEASE)
        if self._pdf is not None and self._pdf.release_tag == tag:
            return self._pdf.body
        fetched = await self._fetcher.fetch_asset(PDF_ASSET_NAME)
        if isinstance(fetched, ArtifactUnavailable):
            return fetched.model_copy(update={"tag": tag})
        if len(fetched) > self._max_asset_bytes:
            return _no_pdf(tag, UnavailableReason.TOO_LARGE)
        self._pdf = _CachedPdf(tag, fetched)
        return fetched


def _initial_state(
    initial: CvDataSnapshot, fetcher: ReleaseFetcher | None
) -> RefreshState:
    """Fresh only when the data came from a release: baked data was never
    compared with the latest one, and must not claim that it was."""
    if fetcher is None:
        return Pinned()
    if isinstance(initial.origin, ReleaseAssets):
        return Fresh(last_success_at=datetime.now(UTC), tag=initial.origin.tag)
    return Stale(
        last_success_at=None,
        last_error="no refresh attempted yet",
        consecutive_failures=0,
    )


def _no_pdf(tag: str | None, reason: UnavailableReason) -> ArtifactUnavailable:
    return ArtifactUnavailable(
        name=PDF_ASSET_NAME, tag=tag, download_url=DEFAULT_RELEASES_URL, reason=reason
    )
