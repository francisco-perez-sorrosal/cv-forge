"""`cv-forge update-data`: citation counts and patent statuses, as published."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

from cv_forge.cli.command import CommandError, Commands
from cv_forge.cli.data_dir import add_data_dir_option, load_data_dir, origin_of
from cv_forge.cli.output import print_envelope
from cv_forge.data.local import RESUME_FILENAME, SEMANTICS_FILENAME
from cv_forge.data.public_record import (
    PageRefusedError,
    PublicRecordError,
    fetch_page,
    parse_scholar_profile,
    scholar_profile_url,
)
from cv_forge.data.update import DataUpdate, plan_update, read_patent_records

_REFUSED = """
  The site turned the request away. To fix:  wait a few minutes and try again,
    or, for Google Scholar, save your profile page from a browser and pass it \
with  --scholar-page FILE"""


def add_to(commands: Commands, shared: argparse.ArgumentParser) -> None:
    parser = commands.add_parser(
        "update-data",
        help="Update citation counts (Google Scholar) and patent statuses "
        "(Google Patents) in a data directory",
        parents=[shared],
    )
    add_data_dir_option(parser)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Say what is out of date and exit 4 if anything is; write nothing",
    )
    parser.add_argument(
        "--scholar-page",
        default=None,
        metavar="FILE",
        help="Read the Scholar profile from a page saved from a browser, for "
        "when Scholar turns the request away",
    )
    parser.set_defaults(run=run)


def run(args: argparse.Namespace) -> int:
    data_dir, snapshot = load_data_dir(args)
    try:
        page = (
            Path(args.scholar_page).read_bytes()
            if args.scholar_page
            else fetch_page(scholar_profile_url(snapshot.resume))
        )
        works = parse_scholar_profile(page)
        patents = read_patent_records(snapshot.resume)
    except (PublicRecordError, OSError) as exc:
        advice = _REFUSED if isinstance(exc, PageRefusedError) else ""
        raise CommandError(
            f"the public record could not be read; nothing was changed.\n  {exc}{advice}",
            exit_code=1,
        ) from exc

    # As bytes: reading or writing text would change its line endings.
    files = [data_dir / name for name in (RESUME_FILENAME, SEMANTICS_FILENAME)]
    texts = {path.name: path.read_bytes().decode() for path in files if path.is_file()}
    update = plan_update(texts, works, patents)
    if update.changes and not args.check:
        (data_dir / RESUME_FILENAME).write_bytes(update.resume_text.encode())

    outdated = bool(update.changes) and args.check
    if args.json:
        print_envelope(
            "update-data",
            origin_of(data_dir),
            [asdict(change) for change in update.changes],
            failed=outdated,
            findings=[{"severity": "warning", "message": n} for n in update.notes],
        )
    else:
        _print_update(update, written=not args.check)
    return 4 if outdated else 0


def _print_update(update: DataUpdate, *, written: bool) -> None:
    if update.changes:
        print("Updated:" if written else "Out of date:")
        for change in update.changes:
            print(f"  {change.entry_id}  {change.field}: {change.old} -> {change.new}")
    elif update.notes:
        print("Nothing to change, but not everything could be settled.")
    else:
        print("Citation counts and patent statuses are up to date.")
    _print_list("Needs a look:", update.notes)
    _print_list("On Google Scholar and not in the data:", update.unlisted)


def _print_list(heading: str, lines: tuple[str, ...]) -> None:
    if lines:
        print(heading, *(f"  {line}" for line in lines), sep="\n")
