"""The directory of CV data a command works on: `--data-dir`, or `CV_DATA_DIR`."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from cv_forge.cli.command import CommandError
from cv_forge.cli.output import Output
from cv_forge.data.local import LocalDataDirError, load_local_dir
from cv_forge.data.snapshot import CvDataSnapshot

_NOT_GIVEN = """\
no CV data directory found.
  render needs resume.yaml; nothing resolved -- --data-dir not given, \
CV_DATA_DIR not set.
  To fix:  cv-forge render -f html --data-dir /path/to/cv/cv-data
    or:    export CV_DATA_DIR=/path/to/cv/cv-data
    or:    cv-forge fetch-snapshot -o ./cv-data     # pulls the latest published data"""


def add_data_dir_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--data-dir", default=None, metavar="DIR")


def load_data_dir(args: argparse.Namespace) -> tuple[Path, CvDataSnapshot]:
    given = args.data_dir or os.environ.get("CV_DATA_DIR")
    if not given:
        raise CommandError(_NOT_GIVEN)
    data_dir = Path(given)
    try:
        return data_dir, load_local_dir(data_dir)
    except LocalDataDirError as exc:
        raise CommandError(str(exc)) from exc


def origin_of(data_dir: Path) -> Output:
    return {"kind": "local_dir", "path": str(data_dir)}
