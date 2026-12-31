#!/usr/bin/env python3
"""Compare the native packages locked here with what Wasmer Edge can install.

Wasmer Edge takes its wheels from `python-registry.wasix.org`, for `cp313` and
`wasix_wasm32` only. A pin of `pyproject.toml` that allows more than that index
holds installs everywhere else and then breaks the deploy, with an error that
does not say why. So the versions locked for linux-64 in `pixi.lock` must be
the highest ones of the index.

Exit codes:
    0  Every package is at the highest version the index has.
    1  A package is above it: tighten its pin, or the next deploy fails.
    2  A package is below it, and none above: its pin could be relaxed.
    3  Could not tell: no network, a package that is missing from the lock file
       or from the index, or a lock file that cannot be read.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

import yaml

PACKAGES = ("pydantic-core", "cryptography", "cffi")
LOCK_FILE = Path(__file__).resolve().parent.parent / "pixi.lock"
LOCKED_PLATFORM = "linux-64"
INDEX_URL = "https://python-registry.wasix.org/simple/{name}/"
# The end of a wheel's name: the Python, the ABI and the platform it is for.
_WHEEL = re.compile(r"[^-]+-(?P<version>[^-]+)-cp313-[^-]+-wasix_wasm32\.whl")
_TIMEOUT_SECONDS = 15.0

type Status = Literal["error", "ceiling_exceeded", "ceiling_stale", "ok"]
# The worst first: the exit code is that of the worst status found.
_EXIT_CODES: dict[Status, int] = {
    "error": 3,
    "ceiling_exceeded": 1,
    "ceiling_stale": 2,
    "ok": 0,
}


@dataclass(frozen=True, kw_only=True)
class Finding:
    """What is known of one package; `reason` says why a check failed."""

    package: str
    resolved_version: str | None = None
    wasix_max_version: str | None = None
    status: Status
    reason: str | None = None

    def __str__(self) -> str:
        locked, highest = self.resolved_version, self.wasix_max_version
        match self.status:
            case "error":
                return f"[ERROR] {self.package}: {self.reason}"
            case "ok":
                return f"[OK] {self.package}: resolved={locked} == wasix_max={highest}"
            case "ceiling_exceeded":
                return (
                    f"[CEILING EXCEEDED] {self.package}: resolved={locked} "
                    f"> wasix_max={highest} -- tighten the pyproject.toml pin"
                )
            case "ceiling_stale":
                return (
                    f"[CEILING STALE] {self.package}: resolved={locked} "
                    f"< wasix_max={highest} -- the pin could be relaxed"
                )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--lock-file", type=Path, default=LOCK_FILE, help="default: %(default)s"
    )
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)

    try:
        locked = locked_versions(args.lock_file)
    except (OSError, ValueError) as error:
        exit_code = _EXIT_CODES["error"]
        if args.json:
            print(
                json.dumps(
                    {"findings": [], "exit_code": exit_code, "error": str(error)}
                )
            )
        else:
            print(f"[ERROR] {error}", file=sys.stderr)
        return exit_code

    findings = [check(package, locked.get(package)) for package in PACKAGES]
    found = {finding.status for finding in findings}
    exit_code = next(code for status, code in _EXIT_CODES.items() if status in found)
    if args.json:
        known = [
            {key: value for key, value in asdict(finding).items() if value is not None}
            for finding in findings
        ]
        print(json.dumps({"findings": known, "exit_code": exit_code}, indent=2))
    else:
        print(*findings, sep="\n")
    return exit_code


def locked_versions(lock_file: Path) -> dict[str, str]:
    """Name -> version of what the lock file installs from PyPI on linux-64."""
    try:
        lock = yaml.safe_load(lock_file.read_text())
        installed = lock["environments"]["default"]["packages"][LOCKED_PLATFORM]
        records = {
            record["pypi"]: record for record in lock["packages"] if "pypi" in record
        }
        wheels = [records[wheel["pypi"]] for wheel in installed if "pypi" in wheel]
        # The project itself is locked without a version.
        return {
            wheel["name"]: wheel["version"] for wheel in wheels if "version" in wheel
        }
    except (yaml.YAMLError, KeyError, TypeError) as error:
        raise ValueError(
            f"{lock_file.name} does not say what it installs on {LOCKED_PLATFORM}"
        ) from error


def check(package: str, locked: str | None) -> Finding:
    if locked is None:
        reason = f"not found in pixi.lock {LOCKED_PLATFORM} packages"
        return Finding(package=package, status="error", reason=reason)
    try:
        highest = highest_on_the_index(package)
    except OSError as error:
        reason = f"WASIX index query failed: {error}"
    else:
        reason = "no cp313/wasix_wasm32 wheel found on WASIX index"
        if highest is not None:
            return Finding(
                package=package,
                resolved_version=locked,
                wasix_max_version=highest,
                status=_compared(_order(locked), _order(highest)),
            )
    return Finding(
        package=package, resolved_version=locked, status="error", reason=reason
    )


def highest_on_the_index(package: str) -> str | None:
    request = urllib.request.Request(
        INDEX_URL.format(name=package), headers={"User-Agent": "check-wasix-ceilings/1"}
    )
    with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
        page = response.read().decode("utf-8", errors="replace")
    names = (
        unquote(address).partition("#")[0].rpartition("/")[2]
        for address in re.findall(r'href="([^"]+)"', page)
    )
    versions = [wheel["version"] for name in names if (wheel := _WHEEL.fullmatch(name))]
    return max(versions, key=_order, default=None)


def _compared(locked: tuple[int, ...], highest: tuple[int, ...]) -> Status:
    if locked == highest:
        return "ok"
    return "ceiling_exceeded" if locked > highest else "ceiling_stale"


def _order(version: str) -> tuple[int, ...]:
    """The numbers of a version, without the index's own suffix (`+wasix.1`)."""
    parts = version.partition("+")[0].split(".")
    return tuple(int(re.sub(r"\D.*", "", part) or 0) for part in parts)


if __name__ == "__main__":
    sys.exit(main())
