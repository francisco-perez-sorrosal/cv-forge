"""`cv-forge export-schemas`: the JSON Schemas `cv` checks its data against."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pydantic import BaseModel

from cv_forge.cli.output import (
    Output,
    output_entry,
    print_envelope,
    print_outputs,
    say,
)
from cv_forge.models.resume import Resume
from cv_forge.models.semantics import SemanticOverlay
from cv_forge.models.two_page import TwoPageSpec

DEFAULT_OUT = Path("schemas")
_DIALECT = "https://json-schema.org/draft/2020-12/schema"
_ORIGIN: Output = {"kind": "pydantic_models"}
_MODELS: dict[str, type[BaseModel]] = {
    "resume": Resume,
    "semantics": SemanticOverlay,
    "two-page": TwoPageSpec,
}


def add_to(
    commands: argparse._SubParsersAction, shared: argparse.ArgumentParser
) -> None:
    parser = commands.add_parser(
        "export-schemas",
        help="Generate schemas/*.schema.json from the Pydantic models",
        parents=[shared],
    )
    parser.add_argument(
        "-o",
        "--out",
        default=None,
        metavar="DIR",
        help=f"Output directory (default: {DEFAULT_OUT})",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check for drift against the current models; write nothing",
    )
    parser.set_defaults(run=run)


def run(args: argparse.Namespace) -> int:
    out_dir = Path(args.out) if args.out else DEFAULT_OUT
    schemas = {
        name: {"$schema": _DIALECT, **model.model_json_schema()}
        for name, model in _MODELS.items()
    }
    if args.check:
        return _check(out_dir, schemas, as_json=args.json)

    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = []
    for name, schema in schemas.items():
        path = _path(out_dir, name)
        path.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n")
        outputs.append(output_entry(name, path))
    print_outputs("export-schemas", _ORIGIN, outputs, as_json=args.json)
    return 0


def _path(out_dir: Path, name: str) -> Path:
    return out_dir / f"{name}.schema.json"


def _check(out_dir: Path, schemas: dict[str, Output], *, as_json: bool) -> int:
    """Report each file that is missing or says something else than its model."""
    paths = {name: _path(out_dir, name) for name in schemas}
    drift: list[Output] = [
        {
            "severity": "error",
            "code": "schema.drift",
            "pointer": f"/{path.name}",
            "message": f"{path} is out of date with the Pydantic models",
            "hint": f"cv-forge export-schemas -o {out_dir}",
        }
        for name, path in paths.items()
        if not path.is_file() or json.loads(path.read_text()) != schemas[name]
    ]
    if as_json:
        print_envelope(
            "export-schemas", _ORIGIN, [], failed=bool(drift), findings=drift
        )
    elif drift:
        say("cv-forge: schema drift detected.")
        for finding in drift:
            say(f"  {finding['pointer']}    {finding['message']}")
            say(f"    To fix:  {finding['hint']}")
    return 4 if drift else 0
