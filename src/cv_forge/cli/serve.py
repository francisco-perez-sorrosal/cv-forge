"""`cv-forge serve`: run the MCP server on this computer."""

from __future__ import annotations

import argparse
from pathlib import Path

from cv_forge.cli.command import Commands
from cv_forge.cli.output import say


def add_to(commands: Commands, shared: argparse.ArgumentParser) -> None:
    parser = commands.add_parser(
        "serve",
        help="Run the MCP server locally (stdio or streamable-http)",
        parents=[shared],
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "http"),
        default="stdio",
        help="stdio (default) or streamable-http",
    )
    parser.add_argument("--port", type=int, default=None, metavar="PORT")
    parser.add_argument(
        "--data-dir",
        default=None,
        metavar="DIR",
        help="Pin to a local data directory instead of the baked snapshot",
    )
    parser.set_defaults(run=run)


def run(args: argparse.Namespace) -> int:
    # Here, so that the other commands start without loading the server.
    from cv_forge.data.bootstrap import (
        StartupError,
        build_provider_from_env,
        pinned_provider,
    )
    from cv_forge.mcp.app import create_app, serve_http
    from cv_forge.mcp.server import bound_provider, mcp

    try:
        provider = (
            pinned_provider(Path(args.data_dir))
            if args.data_dir
            else build_provider_from_env()
        )
    except StartupError as exc:
        say(f"cv-forge: {exc.what}.\n  {exc.why}\n  To fix:  {exc.how}")
        return exc.exit_code
    app = create_app(provider)
    if args.transport == "http":
        serve_http(app, port=args.port)
        return 0
    with bound_provider(provider):
        mcp.run(transport="stdio")
    return 0
