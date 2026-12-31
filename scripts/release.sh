#!/usr/bin/env bash
# Release cv-forge: write the new version where it is stated, commit, tag, and
# move the `vMAJOR` tag, which the publish workflow of `cv` is pinned to.
#
# Usage: scripts/release.sh <major|minor|patch|X.Y.Z> [--dry-run] [--no-push] [--allow-branch]
#
# Examples:
#   scripts/release.sh patch                 # 0.0.5 -> 0.0.6, commit, tag, push
#   scripts/release.sh minor --dry-run       # show what would change
#   scripts/release.sh 1.0.0 --no-push       # commit and tag, to push by hand

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

MAIN_BRANCH="main"
# Each file that states the version, and what its line says before it. The
# package states it for the Edge image, where nothing is installed that could
# say it. `server.json` is the listing in the MCP registry.
VERSION_LINES=(
    'pyproject.toml|version = '
    'src/cv_forge/__init__.py|__version__ = '
    'plugins/cv/.claude-plugin/plugin.json|  "version": '
    'plugins/cv-forge/.claude-plugin/plugin.json|  "version": '
    'server.json|  "version": '
)

info()    { printf '\033[0;34m[INFO]\033[0m %s\n' "$1"; }
success() { printf '\033[0;32m[SUCCESS]\033[0m %s\n' "$1"; }
warning() { printf '\033[1;33m[WARNING]\033[0m %s\n' "$1"; }
error()   { printf '\033[0;31m[ERROR]\033[0m %s\n' "$1" >&2; exit 1; }

usage() {
    cat <<EOF
Usage: $0 <major|minor|patch|X.Y.Z> [--dry-run] [--no-push] [--allow-branch]

  major|minor|patch  Raise that part of the version in pyproject.toml.
  X.Y.Z              Set the version.

  --dry-run       Print every change and command, and do none of them.
  --no-push       Commit and tag here, and leave the push to you.
  --allow-branch  Release from a branch other than '$MAIN_BRANCH'.
EOF
}

SPEC=""
DRY_RUN=0
NO_PUSH=0
ALLOW_BRANCH=0
for arg in "$@"; do
    case "$arg" in
        -h|--help) usage; exit 0 ;;
        --dry-run) DRY_RUN=1 ;;
        --no-push) NO_PUSH=1 ;;
        --allow-branch) ALLOW_BRANCH=1 ;;
        -*) error "Unknown flag: $arg" ;;
        *) [ -z "$SPEC" ] || error "Unexpected extra argument: $arg"; SPEC="$arg" ;;
    esac
done
[ -n "$SPEC" ] || { usage; error "Version spec is required."; }

# Every change goes through here, so a dry run shows what a release does.
run() {
    if [ "$DRY_RUN" -eq 1 ]; then
        info "[DRY RUN] $*"
    else
        "$@"
    fi
}

# Writes the version into its one line and leaves the rest of the file alone:
# writing JSON back would lay out the whole file anew.
write_version() {
    local file="$1" before="$2"
    [ "$(grep -c "^$before\"" "$file")" -eq 1 ] || error "$file does not state its version in one line."
    info "$file: $NEW_VERSION"
    [ "$DRY_RUN" -eq 0 ] || return 0
    sed -i.bak "s/^\($before\)\"[^\"]*\"/\1\"$NEW_VERSION\"/" "$file"
    rm "$file.bak"
}

# --- Preflight ---------------------------------------------------------------

command -v pixi >/dev/null || error "pixi not found on PATH."

BRANCH="$(git branch --show-current)"
if [ "$BRANCH" != "$MAIN_BRANCH" ]; then
    [ "$((DRY_RUN + ALLOW_BRANCH))" -gt 0 ] \
        || error "Not on '$MAIN_BRANCH' (current: $BRANCH). Re-run with --allow-branch if intentional."
    warning "Not on '$MAIN_BRANCH' (current: $BRANCH)."
fi
if [ "$DRY_RUN" -eq 0 ]; then
    git diff-index --quiet HEAD -- || error "Working directory is not clean. Commit your changes first."
fi

# --- The new version ---------------------------------------------------------

VERSION="$(sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml)"
IFS=. read -r MAJOR MINOR PATCH <<<"$VERSION"
case "$SPEC" in
    major) NEW_VERSION="$((MAJOR + 1)).0.0" ;;
    minor) NEW_VERSION="$MAJOR.$((MINOR + 1)).0" ;;
    patch) NEW_VERSION="$MAJOR.$MINOR.$((PATCH + 1))" ;;
    *) NEW_VERSION="$SPEC" ;;
esac
[[ "$NEW_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] \
    || error "Invalid spec '$SPEC' (expected major|minor|patch|X.Y.Z)."

TAG="v$NEW_VERSION"
MAJOR_TAG="v${NEW_VERSION%%.*}"
[ -z "$(git tag -l "$TAG")" ] || error "Tag $TAG already exists. Choose a different version."
info "Version: $VERSION -> $NEW_VERSION (tag $TAG, alias $MAJOR_TAG)"

# --- Write, commit, tag, push ------------------------------------------------

for line in "${VERSION_LINES[@]}"; do
    write_version "${line%%|*}" "${line#*|}"
done
# pixi.lock states the version of this package too.
run pixi install --quiet

run git add pixi.lock "${VERSION_LINES[@]%%|*}"
run git commit -m "chore(release): $TAG"
run git tag "$TAG"
run git tag -f "$MAJOR_TAG" "$TAG"

if [ "$NO_PUSH" -eq 1 ]; then
    warning "--no-push given: nothing is pushed."
else
    run git push origin "$BRANCH" "$TAG"
    run git push -f origin "$MAJOR_TAG"
fi

[ "$DRY_RUN" -eq 1 ] || success "Release $TAG prepared."
info "Pushing $TAG starts .github/workflows/deploy-mcp.yml, which deploys the MCP server."
