"""Releases of the CV data that never leave the computer."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field

from cv_forge.data.release import ArtifactUnavailable, ReleaseManifest


def manifest(tag: str, assets: Mapping[str, bytes] | None = None) -> ReleaseManifest:
    """The `release.json` of a release that holds *assets*, by file name."""
    return ReleaseManifest.model_validate(
        {
            "schema_version": 1,
            "tag": tag,
            "published_at": "2026-09-13T10:04:11Z",
            "cv_forge_version": "1.0.0",
            "assets": {
                name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                for name, data in (assets or {}).items()
            },
        }
    )


def unavailable(
    name: str = "release.json", reason: str = "http_error"
) -> ArtifactUnavailable:
    return ArtifactUnavailable(
        name=name,
        tag=None,
        download_url="https://github.com/francisco-perez-sorrosal/cv/releases/"
        f"latest/download/{name}",
        reason=reason,
    )


@dataclass
class ScriptedReleases:
    """A `ReleaseFetcher` that answers with what a test gives it."""

    manifest: ReleaseManifest | ArtifactUnavailable
    assets: Mapping[str, bytes | ArtifactUnavailable] = field(default_factory=dict)
    fetched: list[str] = field(default_factory=list, init=False)

    async def fetch_manifest(self) -> ReleaseManifest | ArtifactUnavailable:
        return self.manifest

    async def fetch_asset(self, name: str) -> bytes | ArtifactUnavailable:
        self.fetched.append(name)
        return self.assets[name]
