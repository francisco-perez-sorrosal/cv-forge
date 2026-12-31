"""`cv-forge validate`: say what is wrong with a directory of CV data."""

from __future__ import annotations

import argparse

from cv_forge.cli.data_dir import add_data_dir_option, load_data_dir, origin_of
from cv_forge.cli.output import print_envelope, print_findings
from cv_forge.data.local import TWO_PAGE_FILENAME, load_two_page_spec
from cv_forge.models.validation import Finding, validate_overlay, validate_resume
from cv_forge.render.context import CONTACT_STAND_IN
from cv_forge.render.two_page.content import TwoPageSpecError, two_page_content


def add_to(
    commands: argparse._SubParsersAction, shared: argparse.ArgumentParser
) -> None:
    parser = commands.add_parser(
        "validate",
        help="Check a data directory against the schemas and cross-references",
        parents=[shared],
    )
    add_data_dir_option(parser)
    parser.set_defaults(run=run)


def run(args: argparse.Namespace) -> int:
    data_dir, snapshot = load_data_dir(args)
    findings = [
        *validate_resume(snapshot.resume),
        *validate_overlay(snapshot.resume, snapshot.semantics),
    ]
    if two_page := load_two_page_spec(data_dir):
        try:
            two_page_content(snapshot.resume, two_page, CONTACT_STAND_IN)
        except TwoPageSpecError as exc:
            findings += two_page_findings(exc)
    if args.json:
        print_envelope(
            "validate",
            origin_of(data_dir),
            [],
            failed=bool(findings),
            findings=[finding.to_dict() for finding in findings],
        )
    elif findings:
        print_findings(findings)
    return 3 if findings else 0


def two_page_findings(error: TwoPageSpecError) -> list[Finding]:
    return [
        Finding(
            severity="error",
            code="two_page.unresolved",
            pointer=f"/{TWO_PAGE_FILENAME}",
            message=problem,
        )
        for problem in error.problems
    ]
