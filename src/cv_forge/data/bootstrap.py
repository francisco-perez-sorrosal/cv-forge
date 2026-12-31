"""The provider a server starts with, as the environment describes it.

`CV_DATA_DIR` pins it to a directory. Without it, the server starts from the
data baked into its image and follows the releases of `CV_RELEASE_REPO`. What
is wrong with the environment or the data is raised as a `StartupError`, which
says what a person can do about it; printing it is up to who starts the server.
"""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import yaml
from pydantic import ValidationError

from cv_forge.data.local import LocalDataDirError, load_local_dir
from cv_forge.data.provider import DEFAULT_REFRESH_INTERVAL_SECONDS, CvDataProvider
from cv_forge.data.release import DEFAULT_CV_REPO, GitHubReleaseFetcher
from cv_forge.data.snapshot import BakedSnapshot, CvDataSnapshot

_REPO_ROOT = Path(__file__).resolve().parents[3]


class StartupError(Exception):
    """The server cannot start: what is wrong, why, and how to put it right."""

    def __init__(self, what: str, why: str, how: str, *, exit_code: int = 1) -> None:
        super().__init__(f"{what}: {why}")
        self.what = what
        self.why = why
        self.how = how
        self.exit_code = exit_code


def build_provider_from_env() -> CvDataProvider:
    interval = _refresh_interval()
    if data_dir := os.environ.get("CV_DATA_DIR"):
        return pinned_provider(Path(data_dir))
    baked = _load(_baked_data_dir())
    return CvDataProvider(
        initial=replace(
            baked, origin=BakedSnapshot(staged_at=baked.loaded_at, tag=None)
        ),
        fetcher=GitHubReleaseFetcher(
            repo=os.environ.get("CV_RELEASE_REPO", DEFAULT_CV_REPO)
        ),
        interval=interval,
    )


def pinned_provider(data_dir: Path) -> CvDataProvider:
    """A provider that serves a directory and never asks the network."""
    return CvDataProvider(initial=_load(data_dir), fetcher=None)


def _refresh_interval() -> float:
    interval = os.environ.get("CV_REFRESH_INTERVAL", DEFAULT_REFRESH_INTERVAL_SECONDS)
    try:
        return float(interval)
    except ValueError as exc:
        raise StartupError(
            what="invalid CV_REFRESH_INTERVAL",
            why=str(exc),
            how="set CV_REFRESH_INTERVAL to a number of seconds, e.g. "
            f"CV_REFRESH_INTERVAL={DEFAULT_REFRESH_INTERVAL_SECONDS:.0f}",
        ) from exc


def _baked_data_dir() -> Path:
    """What `scripts/deploy.sh` put into the image, or a checkout's `cv-data/`."""
    baked = Path(os.environ.get("CV_BAKED_DIR", _REPO_ROOT / "baked"))
    return baked if baked.is_dir() else _REPO_ROOT / "cv-data"


def _load(data_dir: Path) -> CvDataSnapshot:
    try:
        return load_local_dir(data_dir)
    except LocalDataDirError as exc:
        raise StartupError(
            what="no CV data directory found",
            why=str(exc),
            how="export CV_DATA_DIR=/path/to/cv-data\n"
            "       or:    export CV_BAKED_DIR=/path/to/baked\n"
            f"       or:    place resume.yaml in {_REPO_ROOT / 'cv-data'}",
        ) from exc
    except ValidationError as exc:
        first = exc.errors()[0]
        place = ".".join(map(str, first["loc"])) or "<root>"
        why = f"{data_dir}: {place} -- {first['msg']} ({exc.error_count()} error(s) total)"
        raise _invalid_data(data_dir, why) from exc
    except yaml.YAMLError as exc:
        raise _invalid_data(data_dir, f"{data_dir}: {exc}") from exc


def _invalid_data(data_dir: Path, why: str) -> StartupError:
    return StartupError(
        what=f"{data_dir} is not valid",
        why=why,
        how=f"edit the fields above, then  cv-forge validate --data-dir {data_dir}",
        exit_code=3,
    )
