"""`cv-forge control`: open the control center in the browser."""

from __future__ import annotations

import argparse

from cv_forge.cli.data_dir import add_data_dir_option, load_data_dir
from cv_forge.cli.output import CommandError
from cv_forge.data.local import TWO_PAGE_FILENAME, load_two_page_spec


def add_to(
    commands: argparse._SubParsersAction, shared: argparse.ArgumentParser
) -> None:
    parser = commands.add_parser(
        "control",
        help="Tailor the CV to job offers with an agent, in the browser",
        parents=[shared],
    )
    add_data_dir_option(parser)
    parser.add_argument("--port", type=int, default=None, metavar="PORT")
    parser.add_argument(
        "--model",
        default=None,
        metavar="NAME",
        help="The Claude model to use (default: the one your login uses)",
    )
    parser.add_argument(
        "--no-open", action="store_true", help="Do not open the browser"
    )
    parser.set_defaults(run=run)


def run(args: argparse.Namespace) -> int:
    data_dir, snapshot = load_data_dir(args)
    try:
        # Here, because only this command needs the optional packages.
        from cv_forge.control import launch
        from cv_forge.control.catalogue import Catalogue
    except ModuleNotFoundError as exc:
        raise CommandError(
            f"the control center needs the package '{exc.name}'.\n"
            "  To fix:  pixi run -e control cv-forge control ...",
            exit_code=5,
        ) from exc
    public = load_two_page_spec(data_dir)
    if public is None:
        raise CommandError(
            f"{TWO_PAGE_FILENAME} not found in {data_dir} "
            "(every tailored CV starts from it)"
        )
    try:
        launch.run(
            Catalogue(snapshot.resume, public, snapshot.semantics),
            port=args.port or launch.DEFAULT_PORT,
            model=args.model,
            open_browser=not args.no_open,
        )
    except launch.AlreadyRunningError as exc:
        raise CommandError(str(exc), exit_code=1) from exc
    return 0
