"""What every command prints: paths or a JSON envelope, findings, and errors."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from cv_forge import __version__
from cv_forge.models.validation import Finding

type Output = dict[str, object]


class CommandError(Exception):
    """Stops a command: what to tell the person, and the exit code."""

    def __init__(self, message: str, *, exit_code: int = 2) -> None:
        super().__init__(message)
        self.exit_code = exit_code


def say(message: str) -> None:
    """Tell the person something: stdout carries only what a command made."""
    print(message, file=sys.stderr)


def output_entry(name: str, path: Path) -> Output:
    content = path.read_bytes()
    return {
        "format": name,
        "path": str(path),
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def print_outputs(
    command: str,
    origin: Output,
    outputs: list[Output],
    *,
    as_json: bool,
    release_tag: str | None = None,
) -> None:
    """What a command wrote: an envelope, or one path on each line."""
    if as_json:
        print_envelope(command, origin, outputs, release_tag=release_tag)
        return
    for output in outputs:
        print(output["path"])


def print_envelope(
    command: str,
    origin: Output,
    outputs: list[Output],
    *,
    failed: bool = False,
    findings: list[Output] | None = None,
    release_tag: str | None = None,
) -> None:
    envelope = {
        "command": command,
        "status": "failed" if failed else "ok",
        "cv_forge_version": __version__,
        "data_origin": origin,
        "outputs": outputs,
        "findings": findings or [],
        "release_tag": release_tag,
    }
    print(json.dumps(envelope))


def print_findings(findings: list[Finding]) -> None:
    plural = "" if len(findings) == 1 else "s"
    say(f"cv-forge: data is not valid ({len(findings)} error{plural}).")
    for finding in findings:
        kind = finding.code.partition(".")[0]
        say(f"  [{kind}] {finding.pointer}    {finding.message}")
        if finding.hint:
            say(f"    -> {finding.hint}")
    say("  To fix:  edit the fields above, then  cv-forge validate --data-dir <dir>")
