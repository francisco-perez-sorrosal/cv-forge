"""The `cv-forge` command: `main()` parses the arguments and runs a command.

A command is a module with `add_to`, which declares its arguments, and `run`,
which returns the exit code. What a person can put right is a `CommandError`.
`main()` always returns the exit code, so that tests can call it.
"""

from __future__ import annotations

import argparse
import sys

from cv_forge import __version__
from cv_forge.cli import (
    control,
    export_schemas,
    fetch_snapshot,
    render,
    serve,
    update_data,
    validate,
)
from cv_forge.cli.command import CommandError
from cv_forge.cli.output import say

# In the order `--help` lists them.
_COMMANDS = (
    render,
    validate,
    update_data,
    export_schemas,
    fetch_snapshot,
    serve,
    control,
)

_EXAMPLES = """\
EXAMPLES
  # Preview the CV as HTML from a local cv clone
  cv-forge render -f html --data-dir ../cv/cv-data -o ./out
  # Everything the publish workflow renders, the way CI does it
  cv-forge render -f all --data-dir ../cv/cv-data -o ./out --json
  # Check data before opening a PR (same findings as the cv PR gate)
  cv-forge validate --data-dir ../cv/cv-data
  # Before a release: the latest citation counts and patent statuses
  cv-forge update-data --data-dir ../cv/cv-data
  # Tailor the CV to a job offer, talking with an agent in the browser
  cv-forge control --data-dir ../cv/cv-data
"""

_HELP = (
    "cv-forge — render, validate and serve Francisco Perez-Sorrosal's CV data.\n\n"
    + _EXAMPLES
)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
        if args.command is None:
            say(_EXAMPLES)
            say(f"Run '{parser.prog} --help' for all commands.")
            return 2
        exit_code: int = args.run(args)
        return exit_code
    except CommandError as exc:
        say(f"cv-forge: {exc}")
        return exc.exit_code
    except SystemExit as exc:  # how argparse ends on `--help` or a bad argument
        return exc.code if isinstance(exc.code, int) else 1
    except Exception as exc:  # no traceback for whoever runs a command
        say(f"cv-forge: unexpected error: {exc}")
        return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cv-forge",
        description=_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version", action="version", version=f"cv-forge {__version__}"
    )
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument(
        "--json", action="store_true", help="Emit a machine-readable JSON envelope"
    )
    commands = parser.add_subparsers(dest="command")
    for command in _COMMANDS:
        command.add_to(commands, shared)
    return parser


if __name__ == "__main__":
    sys.exit(main())
