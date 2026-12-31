"""`cv-forge` command-line interface.

`main(argv: list[str] | None = None) -> int` is the whole contract: an
in-process entry point (never `sys.exit` on the happy path) so tests can call
it directly and callers -- including the `cv-forge = "cv_forge.cli.main:main"`
console script -- get an integer exit code either way. `argparse`'s own error
paths (`--help`, `--version`, bad `choices`) still raise `SystemExit`; `main`
is the only place that catches it and turns it back into a return value.

Seven commands: `render`, `validate`, `update-data`, `export-schemas`,
`fetch-snapshot`, `serve` and `control`.

No walk-up discovery: the old `PROJECT_ROOT = Path(__file__).parent.parent`
pattern is retired, not relocated (§1.2). A data directory is named
explicitly -- `--data-dir`, then `$CV_DATA_DIR` -- or `render`/`validate`
exit 2. `render`'s `-o/--out` default was left open by the original design
§1.2`; the orchestrator resolved it to `rendered-cv/` (relative to the
current directory) since that already names the gitignored quick-render
workspace `scripts/render_cv.py` used before this CLI replaced it.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from pydantic import BaseModel
from starlette.types import ASGIApp

from cv_forge import __version__ as CV_FORGE_VERSION
from cv_forge.data.bootstrap import (
    InvalidCvDataError,
    InvalidRefreshIntervalError,
    StartupError,
    describe_startup_error,
    load_snapshot_or_raise,
)
from cv_forge.data.local import (
    RESUME_FILENAME,
    SEMANTICS_FILENAME,
    TWO_PAGE_FILENAME,
    LocalDataDirError,
    load_local_dir,
    load_two_page_spec,
)
from cv_forge.data.provider import CvDataProvider, ReleaseFetcher
from cv_forge.data.public_record import (
    PageRefusedError,
    PublicRecordError,
    fetch_page,
    parse_scholar_profile,
    scholar_profile_url,
)
from cv_forge.data.release import (
    DEFAULT_CV_REPO,
    ArtifactUnavailable,
    GitHubReleaseFetcher,
    format_unavailable,
)
from cv_forge.data.snapshot import DataOrigin, LocalDir
from cv_forge.data.store import ResumeStore
from cv_forge.data.update import DataUpdate, plan_update, read_patent_records
from cv_forge.models.resume import Resume
from cv_forge.models.semantics import SemanticOverlay
from cv_forge.models.two_page import TwoPageSpec
from cv_forge.models.validation import (
    Finding,
    validate_overlay,
    validate_resume,
)
from cv_forge.render.context import CONTACT_STAND_IN
from cv_forge.render.renderers import (
    render_html,
    render_latex,
    render_markdown,
    render_typst,
)
from cv_forge.render.two_page.content import TwoPageSpecError, two_page_content
from cv_forge.typeset.two_page import (
    TYPST,
    DoesNotFitError,
    compile_two_page_pdf,
)

ASSET_STEM = "FranciscoPerezSorrosal_CV"
TWO_PAGE_ASSET = f"{ASSET_STEM}_2pages.pdf"
DEFAULT_RENDER_OUT = Path("rendered-cv")
DEFAULT_SCHEMAS_OUT = Path("schemas")
LATEXMK = "latexmk"
JSON_SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"
FETCH_SNAPSHOT_ASSETS = ("resume.yaml", "resume-semantics.yaml", "release.json")
_SCHEMA_FILES: dict[str, type[BaseModel]] = {
    "resume.schema.json": Resume,
    "semantics.schema.json": SemanticOverlay,
    "two-page.schema.json": TwoPageSpec,
}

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

_TOP_LEVEL_HELP = (
    "cv-forge — render, validate and serve Francisco "
    "Perez-Sorrosal's CV data.\n\n" + _EXAMPLES
)


@dataclass(frozen=True)
class FormatSpec:
    """One entry in the render format registry: source extension + renderer.

    `compiled=True` (only `pdf`) means the extension names the *compiled*
    artifact while `renderer` still produces LaTeX source -- `_render_format`
    is what bridges the two.
    """

    extension: str
    renderer: Callable[[ResumeStore], str]
    compiled: bool = False


_FORMATS: dict[str, FormatSpec] = {
    "md": FormatSpec("md", render_markdown),
    "html": FormatSpec("html", render_html),
    "tex": FormatSpec("tex", render_latex),
    "typst": FormatSpec("typ", render_typst),
    "pdf": FormatSpec("pdf", render_latex, compiled=True),
}
ALL_FORMATS = ("md", "html", "tex", "typst", "pdf")
# Not in the registry: it renders a selection the data directory may not hold,
# so `all` includes it only when `two-page.yaml` is there.
TWO_PAGE_FORMAT = "two-page"


# --- Entry point ---


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return _exit_code(exc)

    if not hasattr(args, "func"):
        _print_no_command_help(parser)
        return 2

    try:
        return args.func(args)
    except SystemExit as exc:
        return _exit_code(exc)
    except Exception as exc:  # last-resort: no traceback for CLI users
        print(f"cv-forge: unexpected error: {exc}", file=sys.stderr)
        return 1


def _exit_code(exc: SystemExit) -> int:
    return exc.code if isinstance(exc.code, int) else 1


def _print_no_command_help(parser: argparse.ArgumentParser) -> None:
    print(_EXAMPLES, file=sys.stderr)
    print(f"Run '{parser.prog} --help' for all commands.", file=sys.stderr)


# --- Parser construction ---


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cv-forge",
        description=_TOP_LEVEL_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version", action="version", version=f"cv-forge {CV_FORGE_VERSION}"
    )
    subparsers = parser.add_subparsers(dest="command")
    common = _common_options_parser()

    render_parser = subparsers.add_parser(
        "render", help="Render CV data to one or more output formats", parents=[common]
    )
    render_parser.add_argument(
        "-f",
        "--format",
        required=True,
        metavar="FMT",
        help="Comma list of formats (md,html,tex,typst,pdf,two-page) or 'all'",
    )
    render_parser.add_argument(
        "-o",
        "--out",
        default=None,
        metavar="DIR|-",
        help=f"Output directory (default: {DEFAULT_RENDER_OUT}), or '-' for stdout",
    )
    render_parser.add_argument("--data-dir", default=None, metavar="DIR")
    render_parser.add_argument(
        "--release-tag",
        default=None,
        metavar="TAG",
        help="Embed a release tag in HTML output (meta tag + footer line); "
        "other formats accept but ignore it",
    )
    render_parser.set_defaults(func=_cmd_render)

    validate_parser = subparsers.add_parser(
        "validate",
        help="Check a data directory against the schemas and cross-references",
        parents=[common],
    )
    validate_parser.add_argument("--data-dir", default=None, metavar="DIR")
    validate_parser.set_defaults(func=_cmd_validate)

    update_data_parser = subparsers.add_parser(
        "update-data",
        help="Update citation counts (Google Scholar) and patent statuses "
        "(Google Patents) in a data directory",
        parents=[common],
    )
    update_data_parser.add_argument("--data-dir", default=None, metavar="DIR")
    update_data_parser.add_argument(
        "--check",
        action="store_true",
        help="Say what is out of date and exit 4 if anything is; write nothing",
    )
    update_data_parser.add_argument(
        "--scholar-page",
        default=None,
        metavar="FILE",
        help="Read the Scholar profile from a page saved from a browser, for "
        "when Scholar turns the request away",
    )
    update_data_parser.set_defaults(func=_cmd_update_data)

    export_schemas_parser = subparsers.add_parser(
        "export-schemas",
        help="Generate schemas/*.schema.json from the Pydantic models",
        parents=[common],
    )
    export_schemas_parser.add_argument(
        "-o",
        "--out",
        default=None,
        metavar="DIR",
        help=f"Output directory (default: {DEFAULT_SCHEMAS_OUT})",
    )
    export_schemas_parser.add_argument(
        "--check",
        action="store_true",
        help="Check for drift against the current models; write nothing",
    )
    export_schemas_parser.set_defaults(func=_cmd_export_schemas)

    fetch_snapshot_parser = subparsers.add_parser(
        "fetch-snapshot",
        help="Download a release's data assets into a directory",
        parents=[common],
    )
    fetch_snapshot_parser.add_argument(
        "-o",
        "--out",
        required=True,
        metavar="DIR",
        help=f"Output directory for {', '.join(FETCH_SNAPSHOT_ASSETS)}",
    )
    fetch_snapshot_parser.add_argument(
        "--tag",
        default=None,
        metavar="CALVER",
        help="Fetch a specific release tag instead of the latest",
    )
    fetch_snapshot_parser.set_defaults(func=_cmd_fetch_snapshot)

    serve_parser = subparsers.add_parser(
        "serve",
        help="Run the MCP server locally (stdio or streamable-http)",
        parents=[common],
    )
    serve_parser.add_argument(
        "--transport",
        choices=("stdio", "http"),
        default="stdio",
        help="stdio (default) or streamable-http",
    )
    serve_parser.add_argument("--port", type=int, default=None, metavar="PORT")
    serve_parser.add_argument(
        "--data-dir",
        default=None,
        metavar="DIR",
        help="Pin to a local data directory instead of the baked snapshot",
    )
    serve_parser.set_defaults(func=_cmd_serve)

    control_parser = subparsers.add_parser(
        "control",
        help="Tailor the CV to job offers with an agent, in the browser",
        parents=[common],
    )
    control_parser.add_argument("--data-dir", default=None, metavar="DIR")
    control_parser.add_argument("--port", type=int, default=None, metavar="PORT")
    control_parser.add_argument(
        "--model",
        default=None,
        metavar="NAME",
        help="The Claude model to use (default: the one your login uses)",
    )
    control_parser.add_argument(
        "--no-open", action="store_true", help="Do not open the browser"
    )
    control_parser.set_defaults(func=_cmd_control)

    return parser


def _common_options_parser() -> argparse.ArgumentParser:
    """Global options, attached to every subcommand via `parents=`.

    Reused as one instance across `add_parser(parents=[...])` calls --
    argparse's documented pattern for shared option groups.
    """
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument(
        "--json", action="store_true", help="Emit a machine-readable JSON envelope"
    )
    parent.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress non-essential stderr output",
    )
    parent.add_argument(
        "-v", "--verbose", action="store_true", help="Increase stderr verbosity"
    )
    parent.add_argument(
        "--no-color", action="store_true", help="Disable ANSI color in stderr output"
    )
    return parent


# --- render ---


def _cmd_render(args: argparse.Namespace) -> int:
    formats = _resolve_formats(args.format)
    if formats is None:
        print(
            f"cv-forge: unknown format in '{args.format}' "
            f"(choose from {', '.join((*_FORMATS, TWO_PAGE_FORMAT))}, or 'all')",
            file=sys.stderr,
        )
        return 2

    if "pdf" in formats and shutil.which(LATEXMK) is None:
        _print_missing_latexmk_error()
        return 5

    data_dir = args.data_dir or os.environ.get("CV_DATA_DIR")
    if not data_dir:
        _print_no_data_dir_error()
        return 2

    try:
        snapshot = load_local_dir(Path(data_dir))
    except LocalDataDirError as exc:
        print(f"cv-forge: {exc}", file=sys.stderr)
        return 2
    store = ResumeStore(snapshot.resume, snapshot.semantics)
    wanted = args.format == "all" or TWO_PAGE_FORMAT in formats
    two_page = load_two_page_spec(Path(data_dir)) if wanted else None
    if args.format == "all" and two_page:
        formats = (*formats, TWO_PAGE_FORMAT)
    if TWO_PAGE_FORMAT in formats:
        if two_page is None:
            print(
                f"cv-forge: {TWO_PAGE_FILENAME} not found in {data_dir} "
                "(it says what the two-page CV holds)",
                file=sys.stderr,
            )
            return 2
        if shutil.which(TYPST) is None:
            _print_missing_typst_error()
            return 5

    if args.out == "-":
        return _render_to_stdout(
            formats, store, json_requested=args.json, release_tag=args.release_tag
        )

    out_dir = Path(args.out) if args.out else DEFAULT_RENDER_OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        outputs = [
            _output_entry(
                fmt,
                _render_two_page(store, two_page, out_dir)
                if fmt == TWO_PAGE_FORMAT
                else _render_format(fmt, store, out_dir, args.release_tag),
            )
            for fmt in formats
        ]
    except TwoPageSpecError as exc:
        _print_validate_findings(_two_page_findings(exc))
        return 3
    except DoesNotFitError as exc:
        print(f"cv-forge: {exc}", file=sys.stderr)
        return 3

    if args.json:
        _print_json_envelope(
            "render",
            _origin_kind(snapshot.origin),
            outputs,
            release_tag=args.release_tag,
        )
    else:
        _print_output_paths(outputs)
    return 0


def _resolve_formats(raw: str) -> tuple[str, ...] | None:
    if raw == "all":
        return ALL_FORMATS
    formats = tuple(f.strip() for f in raw.split(","))
    if not formats or any(f not in _FORMATS and f != TWO_PAGE_FORMAT for f in formats):
        return None
    return formats


def _render_to_stdout(
    formats: tuple[str, ...],
    store: ResumeStore,
    *,
    json_requested: bool,
    release_tag: str | None = None,
) -> int:
    if json_requested or len(formats) != 1 or formats[0] in ("pdf", TWO_PAGE_FORMAT):
        print(
            "cv-forge: -o - requires exactly one non-pdf format and no --json",
            file=sys.stderr,
        )
        return 2
    sys.stdout.write(_render_content(formats[0], store, release_tag))
    return 0


def _render_content(fmt: str, store: ResumeStore, release_tag: str | None) -> str:
    """Only `html` consumes `release_tag`; every other format's renderer
    signature has no such parameter, so this is the one place that decides
    whether it applies -- not a fork the format registry needs to know
    about."""
    if fmt == "html":
        return render_html(store, release_tag=release_tag)
    return _FORMATS[fmt].renderer(store)


def _render_format(
    fmt: str, store: ResumeStore, out_dir: Path, release_tag: str | None = None
) -> Path:
    spec = _FORMATS[fmt]
    if spec.compiled:
        return _render_and_compile_pdf(store, out_dir)
    content = _render_content(fmt, store, release_tag).encode("utf-8")
    path = out_dir / f"{ASSET_STEM}.{spec.extension}"
    path.write_bytes(content)
    return path


def _render_two_page(store: ResumeStore, spec: TwoPageSpec, out_dir: Path) -> Path:
    content = two_page_content(store.resume, spec, CONTACT_STAND_IN)
    return compile_two_page_pdf(content, out_dir / TWO_PAGE_ASSET)


def _render_and_compile_pdf(store: ResumeStore, out_dir: Path) -> Path:
    """Render LaTeX, compile with `latexmk` in a scratch dir, copy the PDF out.

    Compiling outside `out_dir` keeps `latexmk`'s aux files (and any partial
    output from a failed run) from ever landing next to the other formats.
    """
    tex_source = render_latex(store)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        tex_path = tmp_path / f"{ASSET_STEM}.tex"
        tex_path.write_text(tex_source, encoding="utf-8")
        result = subprocess.run(
            [
                LATEXMK,
                "-pdf",
                "-interaction=nonstopmode",
                f"-output-directory={tmp_path}",
                str(tex_path),
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"latexmk failed (exit {result.returncode}):\n"
                f"{result.stdout}\n{result.stderr}"
            )
        dest = out_dir / f"{ASSET_STEM}.pdf"
        shutil.copy2(tex_path.with_suffix(".pdf"), dest)
        return dest


def _output_entry(fmt: str, path: Path) -> dict[str, object]:
    content = path.read_bytes()
    return {
        "format": fmt,
        "path": str(path),
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def _print_output_paths(outputs: list[dict[str, object]]) -> None:
    """Non-`--json` success path (§1.4): stdout carries only artifact paths."""
    for output in outputs:
        print(output["path"])


def _print_json_envelope(
    command: str,
    data_origin: dict[str, object],
    outputs: list[dict[str, object]],
    *,
    status: str = "ok",
    findings: list[dict[str, object]] | None = None,
    release_tag: str | None = None,
) -> None:
    envelope = {
        "command": command,
        "status": status,
        "cv_forge_version": CV_FORGE_VERSION,
        "data_origin": data_origin,
        "outputs": outputs,
        "findings": findings or [],
        "release_tag": release_tag,
    }
    print(json.dumps(envelope))


def _origin_kind(origin: DataOrigin) -> dict[str, object]:
    """`render`'s and `validate`'s data-dir ladder (§1.2) only ever resolves a
    `LocalDir` origin -- `serve` (M1.16) is the first command that can see
    `ReleaseAssets`/`BakedSnapshot`, which get their own mapping there."""
    match origin:
        case LocalDir(path=path):
            return {"kind": "local_dir", "path": str(path)}
        case _:
            raise AssertionError(
                f"unexpected origin from render's data-dir ladder: {origin!r}"
            )


def _print_no_data_dir_error() -> None:
    print(
        "cv-forge: no CV data directory found.\n"
        "  render needs resume.yaml; nothing resolved -- --data-dir not given, "
        "CV_DATA_DIR not set.\n"
        "  To fix:  cv-forge render -f html --data-dir /path/to/cv/cv-data\n"
        "    or:    export CV_DATA_DIR=/path/to/cv/cv-data\n"
        "    or:    cv-forge fetch-snapshot -o ./cv-data     "
        "# pulls the latest published data",
        file=sys.stderr,
    )


def _print_missing_latexmk_error() -> None:
    print(
        "cv-forge: cannot produce pdf -- latexmk is not on PATH.\n"
        "  -f pdf renders LaTeX and compiles it with latexmk (TinyTeX + moderncv).\n"
        "  To fix:  curl -sL https://yihui.org/tinytex/install-bin-unix.sh | sh\n"
        "    or:    cv-forge render -f tex          # source only, no compiler needed",
        file=sys.stderr,
    )


def _print_missing_typst_error() -> None:
    print(
        "cv-forge: cannot produce the two-page PDF -- typst is not on PATH.\n"
        "  To fix:  pixi run -e dev cv-forge render ...    "
        "# the dev environment brings it",
        file=sys.stderr,
    )


# --- validate ---


def _cmd_validate(args: argparse.Namespace) -> int:
    data_dir = args.data_dir or os.environ.get("CV_DATA_DIR")
    if not data_dir:
        _print_no_data_dir_error()
        return 2

    try:
        snapshot = load_local_dir(Path(data_dir))
    except LocalDataDirError as exc:
        print(f"cv-forge: {exc}", file=sys.stderr)
        return 2

    findings = validate_resume(snapshot.resume)
    findings += validate_overlay(snapshot.resume, snapshot.semantics)
    if two_page := load_two_page_spec(Path(data_dir)):
        try:
            two_page_content(snapshot.resume, two_page, CONTACT_STAND_IN)
        except TwoPageSpecError as exc:
            findings += _two_page_findings(exc)
    if args.json:
        _print_json_envelope(
            "validate",
            _origin_kind(snapshot.origin),
            [],
            status="failed" if findings else "ok",
            findings=[f.to_dict() for f in findings],
        )
    elif findings:
        _print_validate_findings(findings)
    return 3 if findings else 0


def _two_page_findings(error: TwoPageSpecError) -> list[Finding]:
    return [
        Finding(
            severity="error",
            code="two_page.unresolved",
            pointer=f"/{TWO_PAGE_FILENAME}",
            message=problem,
        )
        for problem in error.problems
    ]


def _print_validate_findings(findings: list[Finding]) -> None:
    plural = "" if len(findings) == 1 else "s"
    print(
        f"cv-forge: data is not valid ({len(findings)} error{plural}).", file=sys.stderr
    )
    for finding in findings:
        kind = finding.code.split(".", 1)[0]
        print(f"  [{kind}] {finding.pointer}    {finding.message}", file=sys.stderr)
        if finding.hint:
            print(f"    -> {finding.hint}", file=sys.stderr)
    print(
        "  To fix:  edit the fields above, then  cv-forge validate --data-dir <dir>",
        file=sys.stderr,
    )


# --- update-data ---


def _cmd_update_data(args: argparse.Namespace) -> int:
    data_dir = args.data_dir or os.environ.get("CV_DATA_DIR")
    if not data_dir:
        _print_no_data_dir_error()
        return 2
    try:
        snapshot = load_local_dir(Path(data_dir))
    except LocalDataDirError as exc:
        print(f"cv-forge: {exc}", file=sys.stderr)
        return 2

    paths = {
        name: Path(data_dir) / name
        for name in (RESUME_FILENAME, SEMANTICS_FILENAME)
        if (Path(data_dir) / name).is_file()
    }
    try:
        page = (
            Path(args.scholar_page).read_bytes()
            if args.scholar_page
            else fetch_page(scholar_profile_url(snapshot.resume))
        )
        works = parse_scholar_profile(page)
        patents = read_patent_records(snapshot.resume)
    except (PublicRecordError, OSError) as exc:
        _print_public_record_error(exc)
        return 1

    update = plan_update(
        {name: path.read_bytes().decode() for name, path in paths.items()},
        works,
        patents,
    )
    outdated = bool(update.changes)
    if outdated and not args.check:
        paths[RESUME_FILENAME].write_bytes(update.resume_text.encode())

    if args.json:
        _print_json_envelope(
            "update-data",
            _origin_kind(snapshot.origin),
            [asdict(change) for change in update.changes],
            status="failed" if args.check and outdated else "ok",
            findings=[{"severity": "warning", "message": n} for n in update.notes],
        )
    else:
        _print_data_update(update, written=not args.check)
    return 4 if args.check and outdated else 0


def _print_data_update(update: DataUpdate, *, written: bool) -> None:
    if update.changes:
        print("Updated:" if written else "Out of date:")
        for change in update.changes:
            print(f"  {change.entry_id}  {change.field}: {change.old} -> {change.new}")
    elif update.notes:
        print("Nothing to change, but not everything could be settled.")
    else:
        print("Citation counts and patent statuses are up to date.")
    for heading, lines in (
        ("Needs a look:", update.notes),
        ("On Google Scholar and not in the data:", update.unlisted),
    ):
        if lines:
            print("\n".join((heading, *(f"  {line}" for line in lines))))


def _print_public_record_error(exc: Exception) -> None:
    print(
        f"cv-forge: the public record could not be read; nothing was changed.\n  {exc}",
        file=sys.stderr,
    )
    if isinstance(exc, PageRefusedError):
        print(
            "  The site turned the request away. To fix:  wait a few minutes and "
            "try again,\n"
            "    or, for Google Scholar, save your profile page from a browser and "
            "pass it with  --scholar-page FILE",
            file=sys.stderr,
        )


# --- export-schemas ---


def _cmd_export_schemas(args: argparse.Namespace) -> int:
    out_dir = Path(args.out) if args.out else DEFAULT_SCHEMAS_OUT
    schemas = _generate_schemas()

    if args.check:
        drift = _find_schema_drift(out_dir, schemas)
        if args.json:
            _print_json_envelope(
                "export-schemas",
                {"kind": "pydantic_models"},
                [],
                status="failed" if drift else "ok",
                findings=drift,
            )
        elif drift:
            _print_schema_drift_findings(drift)
        return 4 if drift else 0

    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = [
        _write_schema(out_dir / name, schema) for name, schema in schemas.items()
    ]
    if args.json:
        _print_json_envelope("export-schemas", {"kind": "pydantic_models"}, outputs)
    else:
        _print_output_paths(outputs)
    return 0


def _generate_schemas() -> dict[str, dict[str, object]]:
    """Fresh JSON Schema 2020-12 for each model -- the copy `cv`'s CI mirrors."""
    return {
        name: {"$schema": JSON_SCHEMA_DIALECT, **model.model_json_schema()}
        for name, model in _SCHEMA_FILES.items()
    }


def _write_schema(path: Path, schema: dict[str, object]) -> dict[str, object]:
    path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")
    return _output_entry(path.name.removesuffix(".schema.json"), path)


def _find_schema_drift(
    out_dir: Path, schemas: dict[str, dict[str, object]]
) -> list[dict[str, object]]:
    """One finding per file that is missing or does not match a fresh generation."""
    findings: list[dict[str, object]] = []
    for name, expected in schemas.items():
        path = out_dir / name
        on_disk = json.loads(path.read_text()) if path.is_file() else None
        if on_disk != expected:
            findings.append(
                {
                    "severity": "error",
                    "code": "schema.drift",
                    "pointer": f"/{name}",
                    "message": f"{path} is out of date with the Pydantic models",
                    "hint": f"cv-forge export-schemas -o {out_dir}",
                }
            )
    return findings


def _print_schema_drift_findings(findings: list[dict[str, object]]) -> None:
    print("cv-forge: schema drift detected.", file=sys.stderr)
    for finding in findings:
        print(f"  {finding['pointer']}    {finding['message']}", file=sys.stderr)
        print(f"    To fix:  {finding['hint']}", file=sys.stderr)


# --- fetch-snapshot ---


def make_release_fetcher(repo: str, *, tag: str | None = None) -> ReleaseFetcher:
    """The one seam between the CLI and the network -- `fetch-snapshot` and
    `serve` (its baked-snapshot fallback, via `data.bootstrap`) both resolve
    a `ReleaseFetcher` through here, so tests can monkeypatch this attribute
    to inject a no-network fake instead of a real `GitHubReleaseFetcher`."""
    return GitHubReleaseFetcher(repo=repo, tag=tag)


def _cmd_fetch_snapshot(args: argparse.Namespace) -> int:
    repo = os.environ.get("CV_RELEASE_REPO", DEFAULT_CV_REPO)
    fetcher = make_release_fetcher(repo, tag=args.tag)
    result = asyncio.run(_fetch_snapshot_assets(fetcher))
    if isinstance(result, ArtifactUnavailable):
        _print_fetch_unavailable_error(result)
        return 1

    outputs = _write_snapshot_assets(Path(args.out), result)
    if args.json:
        _print_json_envelope("fetch-snapshot", {"kind": "release"}, outputs)
    else:
        _print_output_paths(outputs)
    return 0


async def _fetch_snapshot_assets(
    fetcher: ReleaseFetcher,
) -> dict[str, bytes] | ArtifactUnavailable:
    """Fetch exactly `FETCH_SNAPSHOT_ASSETS`, nothing else.

    `fetch_manifest()` runs first only to fail fast and to source a
    `download_url` when the release cannot be reached at all -- its parsed
    contents are otherwise unused, since each of the three assets is fetched
    by its own fixed filename, not by walking `manifest.assets`.
    """
    manifest = await fetcher.fetch_manifest()
    if isinstance(manifest, ArtifactUnavailable):
        return manifest

    payloads: dict[str, bytes] = {}
    for name in FETCH_SNAPSHOT_ASSETS:
        data = await fetcher.fetch_asset(name)
        if isinstance(data, ArtifactUnavailable):
            return data
        payloads[name] = data
    return payloads


def _write_snapshot_assets(
    out_dir: Path, payloads: dict[str, bytes]
) -> list[dict[str, object]]:
    """Stage all three files in a scratch directory, then move them into
    `out_dir` -- a failure partway through the writes (e.g. a full disk)
    still leaves `out_dir` with none of the three files, the same
    all-or-nothing policy the fetch step already enforces on network failure.
    """
    with tempfile.TemporaryDirectory() as tmp:
        staged = [Path(tmp) / name for name in payloads]
        for path, data in zip(staged, payloads.values(), strict=True):
            path.write_bytes(data)

        out_dir.mkdir(parents=True, exist_ok=True)
        outputs = []
        for path in staged:
            dest = out_dir / path.name
            shutil.move(str(path), str(dest))
            outputs.append(_output_entry(path.stem, dest))
    return outputs


def _print_fetch_unavailable_error(unavailable: ArtifactUnavailable) -> None:
    print(
        f"cv-forge: fetch-snapshot could not download {unavailable.name}.\n"
        f"  {format_unavailable(unavailable)}\n"
        f"  To fix:  check your network connection and retry, or download "
        f"directly:  {unavailable.download_url}",
        file=sys.stderr,
    )


# --- serve ---


def _print_startup_error(error: StartupError) -> None:
    """Render `data.bootstrap.describe_startup_error`'s output in this CLI's
    own `cv-forge:`/two-space-indent style (`_print_no_data_dir_error` and
    friends above). `describe_startup_error` itself stays public API in
    `data/bootstrap.py`, not inlined here, so a future driver can render the
    same (what/why/how/exit_code) mapping with its own print style without
    re-deriving it from the raw exception."""
    print(f"cv-forge: {error.what}.", file=sys.stderr)
    print(f"  {error.why}", file=sys.stderr)
    print(f"  To fix:  {error.how}", file=sys.stderr)


def build_serve_app(args: argparse.Namespace) -> tuple[ASGIApp, CvDataProvider]:
    """Resolve a `CvDataProvider` and build the ASGI app, without binding a
    transport -- `_cmd_serve` calls this, then dispatches stdio/http.

    Data-dir ladder (§1.2, `serve`'s own rung order): `--data-dir` first;
    `data.bootstrap.build_provider_from_env` then checks `$CV_DATA_DIR`
    itself and, failing that, falls through to the baked snapshot with a
    real release fetcher -- the one command where no local
    directory is not an error. `make_release_fetcher` is never on the
    `--data-dir` branch: a local directory yields a `Pinned` provider with
    no fetcher at all.
    """
    from cv_forge.data.bootstrap import build_provider_from_env
    from cv_forge.mcp.app import create_app

    if args.data_dir:
        provider = CvDataProvider(
            initial=load_snapshot_or_raise(Path(args.data_dir)), fetcher=None
        )
    else:
        provider = build_provider_from_env()
    return create_app(provider, stateless=True), provider


def _cmd_serve(args: argparse.Namespace) -> int:
    try:
        app, provider = build_serve_app(args)
    except (LocalDataDirError, InvalidRefreshIntervalError, InvalidCvDataError) as exc:
        error = describe_startup_error(exc)
        _print_startup_error(error)
        return error.exit_code
    if args.transport == "http":
        import uvicorn

        from cv_forge.data.bootstrap import DEFAULT_PORT

        host = os.environ.get("HOST", "0.0.0.0")
        port = args.port or int(
            os.environ.get("PORT", os.environ.get("FASTMCP_PORT", DEFAULT_PORT))
        )
        uvicorn.run(app, host=host, port=port, log_level="info")
        return 0

    from cv_forge.mcp.server import bound_provider, mcp

    with bound_provider(provider):
        mcp.run(transport="stdio")
    return 0


# --- control ---


def _cmd_control(args: argparse.Namespace) -> int:
    data_dir = args.data_dir or os.environ.get("CV_DATA_DIR")
    if not data_dir:
        _print_no_data_dir_error()
        return 2
    try:
        # Here, because only this command needs the optional packages.
        from cv_forge.control import launch
        from cv_forge.control.catalogue import Catalogue
    except ModuleNotFoundError as exc:
        print(
            f"cv-forge: the control center needs the package '{exc.name}'.\n"
            "  To fix:  pixi run -e control cv-forge control ...",
            file=sys.stderr,
        )
        return 5
    try:
        snapshot = load_local_dir(Path(data_dir))
        public = load_two_page_spec(Path(data_dir))
    except LocalDataDirError as exc:
        print(f"cv-forge: {exc}", file=sys.stderr)
        return 2
    if public is None:
        print(
            f"cv-forge: {TWO_PAGE_FILENAME} not found in {data_dir} "
            "(every tailored CV starts from it)",
            file=sys.stderr,
        )
        return 2
    try:
        launch.run(
            Catalogue(snapshot.resume, public, snapshot.semantics),
            port=args.port or launch.DEFAULT_PORT,
            model=args.model,
            open_browser=not args.no_open,
        )
    except launch.AlreadyRunningError as exc:
        print(f"cv-forge: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
