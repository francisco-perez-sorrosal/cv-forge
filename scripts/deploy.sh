#!/usr/bin/env bash
# Deploy the MCP server to Wasmer Edge.
#
# What ships is a stage: the files git tracks and the latest release of the CV
# data, copied to a temporary directory. `anybuild` puts the directory it runs in
# into the image, so never run it in the repository itself.
#
# Usage: scripts/deploy.sh <app-name> [--dry-run] [--allow-dirty]
#   <app-name>      Wasmer app name, such as fps-cv-mcp.
#   --dry-run       Stage everything, list it with the app's environment, stop.
#   --allow-dirty   Deploy with changes to tracked files that are not committed.

set -euo pipefail

USAGE="Usage: scripts/deploy.sh <app-name> [--dry-run] [--allow-dirty]"

APP_NAME=""
DRY_RUN=0
ALLOW_DIRTY=0
for arg in "$@"; do
    case "$arg" in
        --dry-run) DRY_RUN=1 ;;
        --allow-dirty) ALLOW_DIRTY=1 ;;
        --*) echo "deploy.sh: unknown flag '$arg'" >&2; exit 2 ;;
        *) APP_NAME="$arg" ;;
    esac
done
[ -n "$APP_NAME" ] || { printf 'deploy.sh: missing <app-name>.\n%s\n' "$USAGE" >&2; exit 2; }

cd "$(dirname "${BASH_SOURCE[0]}")/.."

fail() {
    echo "deploy.sh: preflight failed -- $1" >&2
    exit 1
}

# The full path of a program: the one asked for if any, or else the first of the
# candidates there is. Full, because the deploy runs from the stage.
find_program() {
    local asked_for="$1" candidate found
    shift
    [ -z "$asked_for" ] || set -- "$asked_for"
    for candidate in "$@"; do
        if found="$(command -v "$candidate")"; then
            echo "$(cd "$(dirname "$found")" && pwd)/$(basename "$found")"
            return
        fi
    done
    return 1
}

# --- Preflight ---------------------------------------------------------------

command -v pixi >/dev/null || fail "pixi not found on PATH"

# The setup-wasmer action says where it installs in WASMER_DIR, and does not
# always put that on PATH.
WASMER="$(find_program "${WASMER_BIN:-}" wasmer "${WASMER_DIR:-$HOME/.wasmer}/bin/wasmer" "$HOME/.wasmer/bin/wasmer")" \
    || fail "wasmer CLI not found (need >= 7.0.0: curl https://get.wasmer.io -sSfL | sh)"
# Below 7 the deploy fails too, but late and without saying why.
WASMER_VERSION="$("$WASMER" --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)"
[ "${WASMER_VERSION%%.*}" -ge 7 ] 2>/dev/null \
    || fail "wasmer CLI is ${WASMER_VERSION:-unparseable}, need >= 7.0.0 (upgrade with: wasmer self-update)"

ANYBUILD="$(find_program "${ANYBUILD_BIN:-}" anybuild "$HOME/.anybuild/bin/anybuild")" \
    || fail "anybuild not found on PATH or in ~/.anybuild/bin (curl -fsSL https://anybuild.run/install | sh)"

# Files git does not track never reach the stage, so they do not matter here.
if [ "$ALLOW_DIRTY" -ne 1 ] && [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    fail "tracked files have changes that are not committed (commit them, or pass --allow-dirty)"
fi

pixi run -e dev python scripts/check_wasix_ceilings.py \
    || fail "WASIX dependency ceiling check failed (scripts/check_wasix_ceilings.py)"

# --- Stage -------------------------------------------------------------------

STAGE="$(mktemp -d "${TMPDIR:-/tmp}/cv-forge-deploy.XXXXXX")"
trap 'rm -rf "$STAGE"' EXIT

git ls-files -z | tar --null -T - -cf - | tar -xf - -C "$STAGE"
# `anybuild` leaves out what .gitignore lists, and that includes baked/.
rm -f "$STAGE/.gitignore"

# What the server answers from until it has fetched the latest release itself. It
# must be published data: without a release to fetch there is no deploy.
pixi run -e dev cv-forge fetch-snapshot -o "$STAGE/baked" \
    || fail "could not fetch the latest release of the CV data"

echo "deploy.sh: staged $(find "$STAGE" -type f | wc -l | tr -d ' ') files in $STAGE"

if [ "$DRY_RUN" -eq 1 ]; then
    echo "--- staged files ---"
    (cd "$STAGE" && find . -type f | sed 's|^\./||' | sort)
    echo "--- env ---"
    sed -n '/^env:/,$p' app.yaml | sed -n 's/^  \([A-Z_]*\): /\1=/p'
    echo "deploy.sh: dry run -- stopping before anybuild/wasmer deploy"
    exit 0
fi

# --- Deploy ------------------------------------------------------------------

cd "$STAGE"
"$ANYBUILD" --platform=wasmer \
    --wasmer-bin "$WASMER" \
    --wasmer-app-owner francisco-perez-sorrosal \
    --wasmer-app-name "$APP_NAME"
