"""`cv-forge fetch-snapshot`: the data of a release, into a directory."""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import tempfile
from pathlib import Path

from cv_forge.cli.command import CommandError, Commands
from cv_forge.cli.output import Output, output_entry, print_outputs
from cv_forge.data.local import RESUME_FILENAME, SEMANTICS_FILENAME
from cv_forge.data.provider import ReleaseFetcher
from cv_forge.data.release import (
    DEFAULT_CV_REPO,
    RELEASE_MANIFEST_ASSET,
    ArtifactUnavailable,
    GitHubReleaseFetcher,
    format_unavailable,
)

ASSETS = (RESUME_FILENAME, SEMANTICS_FILENAME, RELEASE_MANIFEST_ASSET)


def add_to(commands: Commands, shared: argparse.ArgumentParser) -> None:
    parser = commands.add_parser(
        "fetch-snapshot",
        help="Download a release's data assets into a directory",
        parents=[shared],
    )
    parser.add_argument(
        "-o",
        "--out",
        required=True,
        metavar="DIR",
        help=f"Output directory for {', '.join(ASSETS)}",
    )
    parser.add_argument(
        "--tag",
        default=None,
        metavar="CALVER",
        help="Fetch a specific release tag instead of the latest",
    )
    parser.set_defaults(run=run)


def run(args: argparse.Namespace) -> int:
    repo = os.environ.get("CV_RELEASE_REPO", DEFAULT_CV_REPO)
    fetcher = GitHubReleaseFetcher(repo=repo, tag=args.tag)
    outputs = _write(Path(args.out), asyncio.run(_fetch(fetcher)))
    print_outputs("fetch-snapshot", {"kind": "release"}, outputs, as_json=args.json)
    return 0


async def _fetch(fetcher: ReleaseFetcher) -> dict[str, bytes]:
    # First, because it says at once that there is no release, or no sound one.
    _available(await fetcher.fetch_manifest())
    return {name: _available(await fetcher.fetch_asset(name)) for name in ASSETS}


def _available[T](fetched: T | ArtifactUnavailable) -> T:
    if isinstance(fetched, ArtifactUnavailable):
        raise CommandError(
            f"fetch-snapshot could not download {fetched.name}.\n"
            f"  {format_unavailable(fetched)}\n"
            "  To fix:  check your network connection and retry, or download "
            f"directly:  {fetched.download_url}",
            exit_code=1,
        )
    return fetched


def _write(out_dir: Path, assets: dict[str, bytes]) -> list[Output]:
    """Write to a scratch directory first: a full disk then leaves no half of
    the files in `out_dir`."""
    outputs = []
    with tempfile.TemporaryDirectory() as scratch:
        for name, data in assets.items():
            (Path(scratch) / name).write_bytes(data)
        out_dir.mkdir(parents=True, exist_ok=True)
        for name in assets:
            path = out_dir / name
            shutil.move(Path(scratch) / name, path)
            outputs.append(output_entry(path.stem, path))
    return outputs
