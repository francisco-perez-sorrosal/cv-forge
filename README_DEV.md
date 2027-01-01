# cv-forge — Developer Guide

## Setup

### Requirements

- Python 3.13
- pixi (package and environment manager)
- For PDF compilation: `latexmk` (macOS: `brew install latexmk`)
- For deployment: `wasmer` CLI (>=7) and `anybuild`, in the version `deploy-mcp.yml` pins

### Installation

```bash
pixi install                          # install dependencies and set up environment
pixi run -e dev python -m pytest      # the whole suite; the tests on real data run when CV_DATA_DIR names a cv-data directory
```

## Repository Layout

```
src/cv_forge/
  models/          # Pydantic data models (Resume, SemanticOverlay, TailoringSpec)
  render/          # Jinja2 renderers and templates (markdown, LaTeX, HTML, Typst)
  data/            # Data loading and refresh (snapshot, provider, release fetching)
  mcp/             # MCP server, resources, tools, ASGI app
  cli/             # Console script: render, validate, update-data, export-schemas, fetch-snapshot, serve, control
  typeset/         # Runs typst or LaTeX on the two-page CV
  control/         # Control center: adapt the CV to a job offer with an agent, on this machine
plugins/cv/        # Consumer plugin: MCP declaration + skills
plugins/cv-forge/  # Maintainer plugin: edit, publish, deploy skills
schemas/           # Generated JSON schemas (source of truth for cv repo)
scripts/           # Helper scripts (release.sh, deploy.sh, check_wasix_ceilings.py)
.github/workflows/ # CI/CD: publish, deploy-mcp, ci, claude-code-review
```

## CLI Reference

```bash
pixi run cv-forge --version                   # Show version (from pyproject.toml)
pixi run cv-forge --help                      # Show all subcommands
```

### Render

Render CV data to one or more output formats.

```bash
pixi run cv-forge render -f <format> [--data-dir <path>] [-o <output-dir>] [--json] [--release-tag <tag>]
```

**Formats:** `md`, `html`, `tex`, `typst`, `pdf`, `two-page`, `all`

**`--release-tag <tag>`** — embeds the tag in the HTML output's `<meta name="cv-release-tag" content="<tag>">` and footer line; ignored by every other format. The publish workflow passes the pushed `cv` ref here so that the deployed site can be checked for the release it serves.

**Examples:**
```bash
# Render all formats to ./rendered-cv/
pixi run cv-forge render -f all --data-dir ../cv/cv-data

# Print one text format (a PDF needs a directory)
pixi run cv-forge render -f md --data-dir ../cv/cv-data -o - | less

# Render with JSON summary (includes sha256 per output)
pixi run cv-forge render -f all --data-dir ../cv/cv-data --json
```

**Exit codes:** 0 = success, 1 = a failure while rendering, 2 = wrong arguments or no data directory, 3 = the data is not valid, 5 = `latexmk` or `typst` is not installed

### Validate

Check a data directory against schemas and cross-references.

```bash
pixi run cv-forge validate --data-dir <path>
```

Validates `resume.yaml` and `resume-semantics.yaml` against the generated schemas and enforces cross-references (entry IDs, topic names, relationship targets).

**Exit codes:** 0 = valid, 1 = the files do not have the shape of CV data, 2 = no data directory, 3 = a reference or value is wrong

### Update Citations and Patents

Bring the citation counts and patent statuses of a data directory up to date before a release.

```bash
pixi run cv-forge update-data --data-dir <path> --check   # say what is out of date
pixi run cv-forge update-data --data-dir <path>           # write it
```

- **Citation counts** come from the Google Scholar profile that `personal_info.profiles` links to. A paper is matched by its published title. Sentences do not type a count: they write `{citations:<publication id>}` and the number is filled in when the data is loaded.
- **Patent status** comes from Google Patents, at the address in the patent's `url`. When an application was granted, its number, year, status and `url` become those of the patent. For a new application, set `url` to the page of its publication, such as `https://patents.google.com/patent/US20240045911A1/en`.
- The command also lists what it could not match and what the Scholar profile has and the data does not. It adds no paper or patent by itself.

Google Scholar often refuses programs (HTTP 429). The command then changes nothing. Open the address it prints in a browser, save the page and pass it:

```bash
pixi run cv-forge update-data --data-dir <path> --scholar-page ~/Downloads/profile.html
```

**Exit codes:** 0 = up to date or updated, 1 = a page could not be read, 2 = no data directory, 4 = out of date (`--check`)

### Export Schemas

Generate `schemas/*.schema.json` from the Pydantic models.

```bash
pixi run cv-forge export-schemas
```

Outputs two JSON Schema files:
- `schemas/resume.schema.json`
- `schemas/semantics.schema.json`

These are committed to git and mirrored into the `cv` repository for validation.

### Fetch Snapshot

Download a GitHub Release snapshot into a directory (for testing release-based data loading).

```bash
pixi run cv-forge fetch-snapshot -o <dir> [--tag <tag>]
```

**Defaults:** the latest release. The directory (`-o`) must be named.

Downloads the data assets (`resume.yaml`, `resume-semantics.yaml`, `release.json`) into the specified directory.

### Serve

Run the MCP server locally.

```bash
pixi run cv-forge serve [--transport stdio|http] [--port <port>] [--data-dir <path>]
```

**Defaults:** `--transport stdio`, `--port 10000` (or `$PORT`/`$FASTMCP_PORT`). No `--host` flag — bind host is the `HOST` environment variable, default `0.0.0.0`.

**Examples:**
```bash
# Stdio mode (for Claude Code)
pixi run cv-forge serve --transport stdio

# HTTP mode (for browser testing)
pixi run cv-forge serve --transport http
curl http://localhost:10000/mcp \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'

# The same server in Claude Code, beside the released one the `cv` plugin uses
claude mcp add --transport http cv-local http://localhost:10000/mcp
```

### Control Center

A page on your own machine that takes a job offer from a company's job board to an application: **Find** offers, see how each **matches** the CV, **tailor** the two-page CV to one with an agent, **send** it as a PDF, its source or a web page behind a link, and keep what you **applied** to. The line of steps at the top is the same on every sheet; *Your offers* shows each offer under the step where it stands.

```bash
pixi run -e control cv-forge control --data-dir ../cv/cv-data [--port 8765] [--model <model>] [--no-open]
```

- **Needs** `two-page.yaml` in the data directory, and a Claude login (`claude`, then `/login`). It uses that login and not an API key: the program drops the key from its own environment on purpose. LaTeX output needs `lualatex`; Typst, the default, comes with the environment
- **The address it prints** holds a key, which the browser keeps as a cookie. Without it the server answers nothing
- **What it writes** goes to `~/.cv-forge/control` (or `CV_CONTROL_DIR`): one SQLite file and a directory of approved CVs, readable only by you. Claude Code keeps its own transcript of each conversation, with the offer and the CV data, in the folder of `~/.claude/projects/` named after `~/.cv-forge/control/agent`. Delete both to forget everything
- **Publishing** needs `WASMER_TOKEN` or a `wasmer` login. Each link is an app of its own. *Withdraw* deletes that app; a copy somebody saved is theirs
- **CV data is read when it starts.** After editing `resume.yaml`, start it again
- **Data is not carried over between formats.** When the format changes, the program says so and asks you to move the directory away
- **Finding offers.** The Find sheet asks the job boards of the companies on a watchlist, which you change under *What to look for*. Any company on Ashby, Greenhouse or Lever can be added by pasting the link of one of its jobs. It lists the offers of the last month unless you choose another age, ordered by the words they share with the CV; matching one uses your Claude subscription
- **Offers from elsewhere.** *Add one you have* takes the text of an offer and, if you like, its link or who told you of it. Each offer says where it comes from: the company's own board, LinkedIn or another site by its link, or your words. The program does not search LinkedIn and opens no link you give it
- **The match.** Each point an offer asks is wired to the work that shows it, or marked as a gap. The figure beside it is `100 × (points shown) / (points asked)`, where a point shown in part counts half and a required one counts double. Two readings of one offer can differ by a few points
- **Gaps that keep coming back.** What the matched offers ask for and the CV data does not show, each gap with the offers that ask for it and the match they would have without it. Claude joins the gaps that are the same in other words, once after each reading; for those from before, press *Find those that are the same*. Say of each that you have done it, want to learn it, or that it is not for you. What you have done becomes a request to paste into Claude Code in the `cv` repository: the control center itself never changes the CV data. Then start it again and have those offers read again
- The Claude login is for the person who owns it. To host the control center, or let others use it, it needs an API key and a sign-in

Nothing else needs this environment: the server, the renderers and the publish job run without it.

## Data Layer and Environment

### Environment Variables

- **`CV_DATA_DIR`** — Path to a local `cv-data` directory. If set, the server serves it and fetches nothing.
- **`WASMER_TOKEN`** — Secret for Wasmer Edge deployments (only needed for `scripts/deploy.sh` or `deploy-mcp.yml`).

### Startup Behavior

1. MCP server starts with a **baked snapshot** of the latest released CV data (hardcoded at build time via `anybuild`)
2. On first request, the server is immediately ready to answer (no network dependency)
3. Background refresh loop (every 15 minutes) checks GitHub Releases for updates
4. If an update is found, a new snapshot is fetched and swapped atomically
5. If GitHub is unreachable or a release is malformed, the server degrades to stale data (not failure)

**Health check endpoint:** `GET /healthz`

Returns 200 only when a validated snapshot is loaded. Body is JSON:

```json
{
  "status": "ok",
  "origin": {"kind": "release", "tag": "2026.09.14", "published_at": "2026-09-14T12:00:00Z"},
  "release_tag": "2026.09.14",
  "loaded_at": "2026-09-14T12:34:56Z",
  "refresh_state": "fresh",
  "cv_forge_version": "0.0.5",
  "consecutive_failures": 0
}
```

`refresh_state` is one of `pinned` (`CV_DATA_DIR` set, no refresh runs), `fresh`, or `stale` (`last_error` present, `consecutive_failures > 0`); `origin.kind` is one of `local_dir`, `release`, `baked`.

### Testing

```bash
pixi run -e dev python -m pytest                    # full suite
pixi run -e dev python -m pytest -m 'not integration'  # skip integration tests
pixi run -e dev python -m pytest tests/cli/         # CLI tests only
CV_DATA_DIR= pixi run -e dev python -m pytest       # unset CV_DATA_DIR; integration tests auto-skip
```

Integration tests read the real data, from the directory `CV_DATA_DIR` names. Without it they are skipped.

#### Browser tests

`tests/browser/` checks in Chromium what reading the rendered page as text
cannot: choosing a look, the page without script or without its assets, three
levels of disclosure, addresses, the reader's place, the trail, the morph and
its layout cost, print, sideways scroll and reading order, and axe's
accessibility rules. It builds its page from fixture data, needs no `cv-data/`,
and serves it on a local port.

```bash
pixi run -e dev playwright install chromium   # once, and after Playwright is updated
pixi run -e dev test-browser                  # the whole suite, in parallel
pixi run -e dev test-browser -k print --headed -n 0   # one part, in a window you can watch
```

The other commands above leave the suite out, so they need no browser: pytest
collects `tests/browser/` only when the command line names it. When it does and
Chromium is missing, the run stops with the install command.

## Wasmer Deployment

### Deployment Workflow

Two paths to deploy the MCP server to Wasmer Edge:

1. **Automated (GitHub Actions):** `.github/workflows/deploy-mcp.yml` runs on `vX.Y.Z` tags. Requires `WASMER_TOKEN` secret in this repo.
2. **Manual (workstation):** `scripts/deploy.sh` stages files, runs `anybuild`, and uploads to Wasmer.

### Using `scripts/deploy.sh`

```bash
scripts/deploy.sh <app-name> [--dry-run] [--allow-dirty]
```

**Requirements:**
- `wasmer` CLI (>=7): https://docs.wasmer.io/developers/cli
- `anybuild`, in the version `deploy-mcp.yml` pins: `curl -fsSL https://anybuild.run/install | sh`
- `pixi`, and `WASMER_TOKEN` in the environment

**What it does:**
1. Stops if tracked files have changes that are not committed, or if a locked native dependency is above what Wasmer Edge can install
2. Copies the tracked files and the latest release of the CV data to a temporary directory. Without a release to fetch it stops: data that is not published never reaches the image
3. Runs `anybuild` there, which builds the image and deploys it to the app

It does not check the app afterwards. `deploy-mcp.yml` does, and goes back to the version before if the new one fails; by hand, ask `https://<app-name>.wasmer.app/healthz`.

**Example:**
```bash
scripts/deploy.sh fps-cv-mcp --dry-run   # what would ship, and stop
scripts/deploy.sh fps-cv-mcp
```

### Wasmer Configuration

**App names:**
- `fps-cv-mcp` — MCP server (Python, WASIX runtime)
- `fps-cv` — Static HTML CV site (served alongside the MCP app)

The server's environment variables are set in `app.yaml`. None is a secret.

**Dependency ceilings (pinned in `pyproject.toml`):**
- `pydantic>=2.12,<2.13.5` — WASIX index caps at `2.13.4`
- `cryptography>=43,<50.0.1` — Required by `mcp`'s `pyjwt[crypto]`
- `cffi>=2.1,<2.1.1` — Required by cryptography

Run `scripts/check_wasix_ceilings.py` to validate pins before deploying.

### Edge Runtime: Native Extensions

Wasmer Edge runs the server on the `python/python` runtime package that `anybuild` selects: 3.13.20 with the `anybuild` 0.35.0 pinned in `deploy-mcp.yml`. That interpreter imports a native module only from a file whose suffix it probes, and each wheel on the WASIX index ships one suffix, so the two have to agree.

- The runtime probes `.cpython-313-wasm32-wasi.so`, `.abi3.so` and `.so`.
- The index's current builds of `pydantic-core`, `cffi`, `pyyaml`, `markupsafe` and `rpds-py` ship `.cpython-313-wasm32-wasi.so`; `cryptography` ships `.abi3.so`.

They agree, so the deploy installs the index's wheels as they are. Until December 2026 the runtime probed `-wasi-threads` names and `scripts/deploy.sh` vendored renamed copies ahead of site-packages. That shim is gone: once the runtime changed, it shadowed the builds that load.

**When they disagree**, the app dies at import with `ModuleNotFoundError` for a native module (`pydantic_core._pydantic_core`, `_cffi_backend`), `/healthz` answers 500 and `wasmer app logs francisco-perez-sorrosal/fps-cv-mcp` shows the traceback. `deploy-mcp.yml` then re-activates the app version that was live before the deploy and fails the run. By hand: `wasmer app version list --all <app>`, then `wasmer app version activate <id>`.

**Check both sides** after a failed deploy and before raising the `anybuild` pin:

```bash
# What the runtime probes
wasmer run python/python@3.13.20 -- -c "import importlib.machinery as m; print(m.EXTENSION_SUFFIXES)"

# What the index ships for a package
pixi run -e dev uvx pip install pydantic-core --target /tmp/wasix-probe \
  --platform wasix_wasm32 --only-binary=:all: --python-version=3.13 \
  --extra-index-url https://python-registry.wasix.org/simple --no-deps
find /tmp/wasix-probe -name '*.so'
```

**Try the build before tagging.** The deploy path only runs on a release, so run it locally first when the pin, the runtime or `scripts/deploy.sh` changed. This builds what the deploy ships with the pinned `anybuild` and serves it on the local Wasmer runtime:

```bash
stage="$(mktemp -d)"
git ls-files -z | tar --null -T - -cf - | tar -xf - -C "$stage"
rm -f "$stage/.gitignore"                 # as deploy.sh does: baked/ is gitignored
cp -R "$CV_DATA_DIR" "$stage/baked"
(cd "$stage" && anybuild --runner=wasmer --serve-port 18080 --start .)   # anybuild 0.35.0

# in another shell
curl -fsS http://127.0.0.1:18080/healthz
```

### Networking and TLS Verification

The WASIX Python image has no CA certificate store by default. Any outbound HTTPS request with default TLS verification fails with `CERTIFICATE_VERIFY_FAILED`. The MCP server uses `certifi` to provide roots: `src/cv_forge/data/release.py` creates an SSL context explicitly and passes it to the HTTP client. Any new code that makes outbound HTTPS calls must do the same:

```python
import ssl
import certifi

ssl_context = ssl.create_default_context(cafile=certifi.where())
# pass ssl_context to httpx2, requests, urllib, etc. as verify=ssl_context
```

### Deployment Security

Two environment variables control DNS-rebinding protection on the MCP server:

- **`CV_TRUST_HOST`** — Set to `1` on Wasmer Edge (where the platform validates the public hostname in front of the app). Disables the SDK's DNS-rebinding check entirely. **Never set in development** (or set to empty string); local testing relies on the check to reject spoofed requests.
- **`CV_ALLOWED_ORIGINS`** — Comma-separated list of allowed origins, e.g. `http://localhost:3000,http://127.0.0.1:3001`. Extends the built-in list (`127.0.0.1`, `localhost`, `[::1]`, `testserver`) without disabling the check.

The check rejects ASGI requests whose `Host` or `Origin` header does not match an allowed value. This is the SDK's built-in protection against DNS-rebinding attacks and is left enabled except on Wasmer Edge.

### Deployment Verification

**Health check endpoint:** `GET https://fps-cv-mcp.wasmer.app/healthz`

Returns 200 only when a validated snapshot is loaded. The JSON body includes:
- `status: "ok"` — snapshot loaded and valid
- `origin.kind` — `"baked"` (startup), `"release"` (fetched from GitHub), or `"local_dir"` (from `CV_DATA_DIR`)
- `last_error` — why the last refresh failed; only there when `refresh_state` is `stale`
- `consecutive_failures` — count of consecutive failed refresh attempts
- `cv_forge_version` — the version of the running code, `__version__` of the package

**Diagnostic tools:**
- `wasmer app logs fps-cv-mcp` — tails live stderr + structured logs (errors, refresh attempts)
- `wasmer app env fps-cv-mcp` — displays environment variables set in the app's configuration
- HTTP response header `x-edge-request-outcome` — indicates platform-level request routing (`workload_success`, `workload_failure`, etc.)

Note: `wasmer deploy` probes `/` (not configurable) and reports a false "fails with a non-success status code of 404" for apps serving only `/mcp` and `/healthz` — this is expected and does not indicate a failure. The real proof is a 200 response from `/healthz`.

## Development Workflow

### Adding a New Render Format

1. Add a template file `src/cv_forge/render/templates/cv.<ext>.j2`
2. Add its environment (the filters it calls) in `src/cv_forge/render/environment.py` and a renderer function in `src/cv_forge/render/renderers.py`
3. Add it to `_SOURCES` in `src/cv_forge/cli/render.py`, and to `FORMATS` in `src/cv_forge/mcp/formats.py`
4. Add tests in `tests/cli/test_render.py`
5. Update `.github/workflows/publish.yml` to include the new format in release assets

### Adding a New Tool or Resource

1. Create the tool/resource in a new or existing file under `src/cv_forge/mcp/tools/` or directly in `resources.py`
2. Use the `@mcp.tool()` or `@mcp.resource()` decorator
3. A new tool module is registered by importing it in `src/cv_forge/mcp/app.py`, next to the others
4. Add tests in `tests/mcp/`

### Site Assets

The public page may load scripts and fonts from its own origin. They are
vendored under `deploy/site/static/assets/`, which the publish workflow
copies into the site's `public/` directory. The page names them by relative
address (`assets/...`) and works in full without them.

- `assets/vendor/<name>-<version>/`: scripts, registered by name in
  `SCRIPT_ASSETS` in `src/cv_forge/render/html_themes.py`. A theme's effects
  module lists the names it needs and the page fetches only those.
- `assets/fonts/<name>-<version>/`: WOFF2 files, named in the `@font-face`
  rules of the theme that uses them (`_theme_<id>.css.j2`).
- `assets/README.md`: the record of every file, with its package, version,
  size and licence. A test fails when a vendored directory is not listed
  there or has no licence file.

To preview the page with its assets, serve a directory that holds both:

```bash
pixi run cv-forge render -f html -o tmp/site --data-dir <cv-data>
mv tmp/site/FranciscoPerezSorrosal_CV.html tmp/site/index.html
cp -R deploy/site/static/. tmp/site/
python3 -m http.server 8000 --bind 127.0.0.1 --directory tmp/site
# http://127.0.0.1:8000/?theme=blueprint&motion=on
```

To update a vendored library or font:

1. Read the new version's licence on the project's own site. Do not vendor a
   file whose licence forbids redistribution.
2. Download the tarball at the exact version from the npm registry and check
   it against the registry's `dist.integrity` (`npm pack <name>@<version>`
   does both). Do not run `npm install`: no package script should run.
3. Copy only the files the page loads into a new directory named with the
   new version, with the licence text beside them. The site serves
   `assets/**` as immutable, so never change a file under an existing path.
4. Point the page at the new path (`SCRIPT_ASSETS`, or the theme's
   `@font-face`) and delete the old directory.
5. Update `deploy/site/static/assets/README.md` and run the tests.

### Running Tests Locally

Use the `-e dev` flag to ensure `pytest` and other dev tools resolve correctly:

```bash
pixi run -e dev python -m pytest tests/cli/test_render.py::TestReleaseTag -v
```

### Lint, Format and Types

`ruff` lints and formats, and `mypy --strict` checks the types of `src/`, `scripts/` and `main.py`. Both are locked in `pixi.lock`, and CI runs the same task:

```bash
pixi run -e dev check           # everything CI checks before the tests
pixi run -e dev ruff check --fix .
pixi run -e dev ruff format .
```

## Troubleshooting

### Common Issues

**`pyenv: <tool>: command not found` during tests:**
- The `-e dev` flag scopes `pytest` to the pixi dev environment. Use `pixi run -e dev python -m pytest`, not bare `pytest`.

**`CV_DATA_DIR` unset and no `cv-data/` directory found:**
- Integration tests gracefully skip when the CV data is unavailable. Set `CV_DATA_DIR` to the `cv-data/` of a clone of the `cv` repository.

**Wasmer deployment fails with WASIX ceiling exceeded:**
- Check `scripts/check_wasix_ceilings.py` output. Pydantic, cryptography, or cffi may need a downgrade. See `FEEDBACK.md` for known issues.

For additional support or to file a Wasmer-related friction report, see `FEEDBACK.md`.
