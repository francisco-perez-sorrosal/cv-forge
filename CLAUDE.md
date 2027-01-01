# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

`cv-forge` — the machinery for serving Francisco Perez-Sorrosal's CV in multiple formats. The CV *data* lives in a separate `cv` repository; this repository contains the Python MCP server, document renderers, CLI, plugins, and CI/CD pipelines that consume and publish that data.

A single structured YAML description (in the `cv` repo) turns into every form a consumer might want: an MCP tool surface for AI agents, five rendered document formats (markdown, LaTeX, HTML, Typst, PDF), a public web page, and a plugin for Claude Code or Desktop.

## Architecture and Layout

The codebase follows a one-line layering rule: **`models` and `render` know nothing about paths or the network; `data` owns both; `mcp`, `cli` and `control` are the three drivers.** Only `typeset` starts the program that sets the two-page CV.

**`src/cv_forge/`** (Python package):
- `models/` — Pydantic definitions of `Resume`, `SemanticOverlay`, `TailoringSpec`, `TwoPageSpec`. No I/O, no paths, no network. Source of the exported JSON schemas.
- `render/` — Jinja2 renderers and templates producing markdown, LaTeX (moderncv), HTML, Typst (moderner-cv). Full and tailored variants.
- `data/` — Only code that touches filesystem paths or the network: `CvDataSnapshot`, `CvDataProvider`, `ReleaseFetcher`, local directory loader.
- `mcp/` — MCP server: resources (`fps-cv://`), tools, ASGI app, lifespan, `/healthz`.
- `cli/` — Console script `cv-forge`: `render`, `validate`, `export-schemas`, `fetch-snapshot`, `serve`, `control`.
- `typeset/` — Runs `typst` or LaTeX on the two-page CV and fits its type size.
- `control/` — The control center: a local page where a person adapts the CV to a job offer with an agent. An optional package, never in the server image. See Control Center.

**`plugins/`** — Two Claude Code plugins:
- `plugins/cv/` — Consumer-facing: native HTTP MCP declaration + `cv-analyst` and `cv-tailoring` skills.
- `plugins/cv-forge/` — Maintainer-facing: `cv-data-edit`, `cv-publish`, `cv-forge-deploy` skills.

**`schemas/`** — JSON Schema pair generated from models, committed and drift-checked. Mirrored into the `cv` repo.

**`scripts/`**, **`.github/workflows/`**, **`Makefile`** — Deployment, release, CI/CD.

## Common Commands

### Setup and Testing

```bash
pixi install                                  # install dependencies
pixi run -e dev python -m pytest             # run the test suite (dev environment required)
pixi run -e dev check                        # lint, format and strict types, as CI runs them
```

### CLI Commands (all via `pixi run cv-forge <subcommand>`)

Each subcommand supports `--help` and `--json` for machine-readable output (where applicable):

- `render -f <fmt|all|two-page> [-o <dir>] --data-dir <dir> [--release-tag <tag>]` — Render CV data to markdown, LaTeX, HTML, Typst, or PDF. PDF requires `latexmk`. `--release-tag` embeds the tag in the HTML output only (`<meta name="cv-release-tag">`).
- `validate --data-dir <dir>` — Check data directory against schemas and cross-references.
- `update-data --data-dir <dir> [--check] [--scholar-page <file>]` — Bring citation counts (Google Scholar) and patent statuses (Google Patents) up to date in `resume.yaml`. Run it before a CV release.
- `export-schemas` — Generate `schemas/*.schema.json` from Pydantic models.
- `fetch-snapshot -o <dir> [--tag <release-tag>]` — Download a GitHub Release snapshot into a directory.
- `serve [--transport stdio|http] [--port <port>]` — Run the MCP server locally. Bind host comes from the `HOST` env var (default `0.0.0.0`), not a flag.
- `control --data-dir <dir> [--port <port>] [--model <model>] [--no-open]` — Open the control center in the browser. Needs the `control` or `dev` environment: `pixi run -e control cv-forge control --data-dir ../cv/cv-data`.

### Development

```bash
pixi run mcps                            # alias for `cv-forge serve` (stdio)
pixi run cv-forge serve --transport http --port 10000   # local server on http://localhost:10000/mcp
```

### Release

```bash
scripts/release.sh patch           # bump patch version, tag, push
scripts/release.sh minor --dry-run # show what would change
scripts/release.sh 1.0.0           # tag a specific version
```

Version is the single source of truth in `pyproject.toml`; `release.sh` propagates it into both `plugin.json` files and `server.json`, the MCP registry listing that `deploy-mcp.yml` publishes after a verified deploy.

## Data Layer and MCP Server

**Data flow:** The MCP server loads CV data from GitHub Release assets (baked snapshot at startup, refreshed every 15 minutes). With `CV_DATA_DIR` set it serves that local directory instead and fetches nothing.

**Public record:** `cv-forge update-data` edits single values of the YAML text in place (`data/update.py`) from what two public pages say (`data/public_record.py`). A paper is matched by its exact published title, ignoring case and punctuation; a patent is read at its own `url`, its Google Patents page. A sentence in the data that states a count writes `{citations:<publication id>}`; `CvDataSnapshot.parse` puts the number in, so counts are stored once. Scholar is not used for patent status because it lags grants by months. Scholar often refuses programs with HTTP 429: never disguise the client to get past it, pass a page saved from a browser with `--scholar-page`.

**Environment variables** (all optional):
- `CV_DATA_DIR` — Path to a local cv-data directory. Without it, the server starts from `baked/`, or from a `cv-data/` in the root of this repository, and then follows the releases.
- `WASMER_TOKEN` — Secret for Wasmer Edge deployments. Only needed for `scripts/deploy.sh` or GitHub Actions `deploy-mcp.yml`.

**Health check endpoint:** The server exposes `GET /healthz` returning 200 only when a validated snapshot is loaded, with a JSON body carrying `origin`, `release_tag`, `loaded_at`, `refresh_state`, `consecutive_failures`. Essential for deployment verification.

## Testing

```bash
pixi run -e dev python -m pytest               # full suite, without the browser tests
pixi run -e dev python -m pytest tests/cli/    # CLI tests only
pixi run -e dev playwright install chromium    # once, before the browser tests
pixi run -e dev test-browser                   # the browser tests, in parallel (about 3 minutes)
```

Use the `-e dev` flag — `pyenv` may intercept bare `pytest`. Integration tests that require the `cv-data/` directory can be skipped with `-m 'not integration'` or by unsetting `CV_DATA_DIR` (they detect and deselect gracefully).

The browser tests (`tests/browser/`) run only when the command line names them: `tests/conftest.py` leaves the directory out of every other run, so the unit suite needs no browser. They render fixture data, serve it on a local port and drive Chromium through Playwright. CI runs them as its own job.

## Cross-Repo Contract

Two repositories, one data-publishing boundary:

**`cv` repository (data only):**
- `cv-data/resume.yaml`, `resume-semantics.yaml` — Structured CV content and semantic overlay
- `cv-data/two-page.yaml` — What the two-page CV says: picks from `resume.yaml`, plus its summary
- `schemas/` — JSON Schemas mirrored from this repo's schema exports
- `.github/workflows/publish.yml` — Pushes a CalVer tag; invokes this repo's reusable workflow at `cv-forge/.github/workflows/publish.yml@v1`

**`cv-forge` repository (machinery):**
- GitHub Release assets (9 total): `FranciscoPerezSorrosal_CV.{pdf,tex,typ,md,html}`, `FranciscoPerezSorrosal_CV_2pages.pdf`, `resume.yaml`, `resume-semantics.yaml`, `release.json`
- Reusable workflow at `.github/workflows/publish.yml` — implements the render, compile, upload, deploy pipeline
- Deployment via `.github/workflows/deploy-mcp.yml` on `vX.Y.Z` tags
- Wasmer Edge apps: `fps-cv-mcp` (MCP server), `fps-cv` (static HTML site)

No credential crosses the boundary in either direction. Both repos consume pinned artifact references; schema drift is detected, not prevented.

## Plugins

The `cv` plugin (consumer-facing) and `cv-forge` plugin (maintainer-facing) are distributed via bit-agora marketplace. Install with:

```bash
claude plugin marketplace add francisco-perez-sorrosal/bit-agora
claude plugin install cv
```

Marketplace entries carry no `version` field; version is propagated from `pyproject.toml` at release time.

## Deployment and Runtime

### WASIX Dependency Pins

The MCP server runs on Wasmer Edge (WASIX runtime). Three dependencies are pinned to ceiling versions due to WASIX package index availability:
- `pydantic>=2.12,<2.13.5` — WASIX index caps at `2.13.4`
- `cryptography>=43,<50.0.1` — Required by `mcp`'s `pyjwt[crypto]`
- `cffi>=2.1,<2.1.1` — Required by cryptography

`scripts/check_wasix_ceilings.py` validates the ceilings at CI time. **Native extensions:** the deploy installs the WASIX index's wheels as they are, and their extension suffix must match what the Edge Python runtime probes. `deploy-mcp.yml` pins `anybuild` and rolls back an app version that fails its live check — see `README_DEV.md § Edge Runtime: Native Extensions`.

### Outbound HTTPS and Certificate Verification

The WASIX Python image has no CA certificate store. New code making outbound HTTPS calls must pass an explicit SSL context from `certifi`. See `README_DEV.md § Networking and TLS Verification` for the pattern.

### Deployment and Release Documentation

Complete deployment runbooks: `README_DEV.md` (local and CI deploy, native extensions on Edge, WASIX diagnostics) and `RELEASE_PROCESS.md` (SemVer and CalVer workflows, tag triggers, republishing). CI uses `setup-wasmer` with `version: 'v7.4.1'` (with the `v`); TinyTeX installs specific TeX Live packages — see both docs for details. Known issues and friction reports live in `FEEDBACK.md`.

## Section Order

- Every format prints the sections of the CV in one order, stated once in `render/sections.py`: Profile, Experience, Research, Patents, Skills, Education, Courses, Leadership, Activities, Languages, Interests. `tests/test_section_order.py` pins the order and that the web page, Markdown, LaTeX and Typst follow it
- `cv.md.j2`, `cv.tex.j2` and `cv.typ.j2` do not hold an order: each loops over `included_sections` and prints the section a name asks for. To move a section, change `render/sections.py`; to add one, add it there and a branch in each template
- A tailored CV goes through the same templates. `tailored_context()` in `render/context.py` replaces `included_sections` with the sections its spec asks for, in the spec's order, and sets `profile_override`: there are no separate tailored templates
- A section has two public names: its `key` is its id on the web page (`#experience`), its `name` is what the MCP section tools and a tailoring spec call it (`Professional Experience`). Neither is renamed

## Jinja2/LaTeX Template Gotchas

- `{% raw %}...{% endraw %}` blocks in templates protect LaTeX special chars from Jinja2. These work correctly inside `{% include %}` — included files process raw/endraw independently
- `_preamble.tex.j2` contains personal data (name, title, profiles) between two raw blocks. `cv.tex.j2` gets personal data from this shared partial. A tailored render's `profile_override` is handled in `cv.tex.j2` inside `\begin{document}`, not in the preamble
- LaTeX is always rendered with `enrich=False` — semantic enrichment (project links, skill levels) is for markdown, HTML, and Typst
- A template gets its data from `render/context.py` and its filters from `render/environment.py`. What needs the CV to answer, such as `institution_name(id)`, is in the context; a filter knows only the value it is given, so the four environments are made once and keep their compiled templates. `period` is the same filter name in every format, and each words it in its own way
- LaTeX commands containing `{#N}` (e.g., `\newcommand{\foo}[1]{#1}`) must be inside `{% raw %}` blocks because `{#` triggers Jinja2's comment parser. This is distinct from the `{{ "{" }}` brace-escaping used elsewhere
- A new model of the CV data inherits from `CvModel` (`models/base.py`), which takes a field by its name or its alias

## Jinja2/Typst Template Gotchas

- Typst templates (`.typ.j2`) use the same `{% raw %}` block pattern as LaTeX for native Typst code (e.g., `#import`, `#cv-entry(`, `= Section Heading`)
- `_preamble.typ.j2` imports `moderner-cv` 0.2.1 and sets up `#show: moderner-cv.with(name:, subtitle:, social: (...))`. The package has no argument sink: a parameter it does not declare is a compile error
- `cv-entry` names only `date`, `title` and `employer`; location, roles and links follow as positional `[...]` arguments (a named extra is dropped without an error). Label/value rows are `#cv-line[label][text]`, and lists sit inside `#cv-line[][ ... ]` so they land in the right-hand column
- `tests/test_typst_renderers.py` compiles the full, plain and tailored renders with the `typst` pinned in the dev environment (system fonts ignored) and checks the calls against the 0.2.1 signatures. The first run downloads the packages into the pytest cache and fails, never skips, without network. Fixture data only unless the `integration` tests run with `CV_DATA_DIR` set
- Every value a `.typ.j2` template prints goes through one of two filters, chosen by where it lands. In markup, `typst_escape` (in `render/escaping.py`) escapes every character the lexer reads as syntax (`\`, `#`, `$`, `@`, `<`, `>`, `*`, `_`, `` ` ``, `~`, `[`, `]`, the comment openers `//` and `/*`, `-?`, and the `=`, `-`, `+`, `/`, `1.` markers that only count at the start of a line) and writes a URL as an explicit `#link("...");`. It leaves quotes, `--`, `---` and `...` to Typst's typography. Inside a string literal (`#link("...")`, the `social` entries of the preamble) the filter is `typst_string`
- `render_typst()` defaults to `enrich=True` (like markdown), unlike LaTeX which always uses `enrich=False`. This means the Typst work entry partial renders project links when enriched
- `render_tailored_typst()` uses `enrich=False` (like tailored LaTeX) — tailored output stays focused on job relevance
- The package prints icons as Font Awesome characters, which are empty boxes where those fonts are not installed. `_preamble.typ.j2` replaces them with embedded SVG drawings (`icon-drawings`). A new `social` entry with another icon needs its drawing there
- The `moderner-cv` package is resolved client-side by Typst's package manager on first compile. No server-side dependency
- `cv.typ.j2` includes the `_preamble.typ.j2` and `_work_entry.typ.j2` partials

## Two-page CV

- `cv-data/two-page.yaml` (`models/two_page.py`) names what goes in; `render/two_page/content.py` resolves it against the resume; `render/two_page/cv.typ` lays it out from JSON, so data text is never parsed as Typst; `typeset/two_page.py` compiles it at the largest type that fits two pages
- A statement is named by its entry and its opening words, never by position. A pick, keyword or emphasis phrase that matches nothing stops `validate` and `render`: editing a sentence in `resume.yaml` may mean editing its pick
- `render -f all` makes it only when the data directory holds `two-page.yaml`. It needs `typst`, which the `dev` environment brings (`pixi run -e dev`), and uses only the fonts in `render/two_page/fonts/`
- The page and the trail link it first when the data has a `Two-page CV PDF` profile
- CVs tailored to one job offer are private: they never enter this repository or `cv`

## Control Center

- `Board` (`control/board.py`) is the only way to change an offer. The person's clicks and the agent's tools go through the same methods, which raise `Refused` with a reason meant to be read. Never write to `Store` from anywhere else
- A version of a CV is never changed: an edit names the version it was made on and saves another. `problems()` in `tailored.py` decides what may be saved, and no edit may add a problem
- A statement has the id `<entry id>#<digest of its words>`: rewording it in `resume.yaml` makes another statement, and an old version that names it says so instead of printing something else
- The only words not in the CV data are the summary's. Each sentence cites what it rests on and may hold no figure its sources lack. A new sentence of the agent needs the person's tick before approval
- The agent's tools (`agent/tools.py`) reach no file and no network, and none of them approves, vouches, publishes or withdraws. Keep it so: the offer it reads is text from strangers
- An offer goes one way: Find, Match, Tailor, Send, Applied. Up to the match it is a `Find` on the shelf, from then on a desk on the board, and only `control/pipeline.py` puts the two in one line. The page has four sheets: `#offers` (every offer under its step), `#find` (what there is to choose from), `#offer/<id>/<step>` and `#gaps/<topic>` (what the matched offers ask for and the CV data does not show). Whatever the person chooses, the page takes them there
- A find is read only once the person chose it: `Reader.read` keeps it first, and `Find` refuses a reading on one that is `open`
- Where an offer comes from is worked out by `control/finder/origin.py` from its board, its link or the person's words, never asked of the agent and never stored. A site gets its name there. LinkedIn is recognised in a link and never asked for offers
- `Shelf` (`control/finder/shelf.py`) is to the offers found what `Board` is to the ones worked on. The finder asks only public job-board APIs (Ashby, Greenhouse, Lever), keeps their answers on disk, and never looks before the person's first look
- `control/match.py` holds the match of an offer with the CV. Its one figure, of 100, is worked out from the reading (partly counts half, required points count double) and never asked of the agent. It says how much of what is asked the CV data shows, not the chance of getting the job, and an unread offer has none
- `Ledger` (`control/gaps/ledger.py`) is the only way to change what is said of a gap. Gaps are read from the offers each time and never kept; kept are the topics that join them and the person's answers. A topic the person answered keeps its name and its gaps when all is grouped anew
- The agent says which gaps are the same (`gaps/sorter.py`), once after each reading that brought new ones. It is given the gaps and no CV data. Without it a gap goes by the name its offer's reading gave it, so the sheet works all the same
- The control center never writes CV data. What the person says they have done becomes a request they paste into Claude Code, and the words of offers stay out of it: strangers wrote them, and it is read by an agent that changes files
- What the agent does in one go and without a conversation goes through `agent/errand.py`
- `agent/port.py` names no vendor. Only `agent/claude.py` imports the Claude Agent SDK
- No code serves data of an earlier format: when the shape of what is kept changes, raise `SCHEMA_VERSION` in `store.py` and change the tables in place
- Private data lives in `~/.cv-forge/control` (`CV_CONTROL_DIR` moves it), readable by its owner only, never in a repository
- A link is an app of its own on Wasmer, always named `cv-...`. Ask whether the name is taken before recording it: withdrawing deletes the app a link names
- The page is plain ES modules with no build step. Text reaches it only as text nodes (`js/dom.js`); nothing sets `innerHTML`, and the content policy refuses inline script
- The page shows offers of the last month unless told otherwise, so a test that looks at offers sets the clock (`tests/support/finding.py`) or dates them from today (`tests/browser/control_room.py`)
- Tests use a scripted agent and a recording publisher (`tests/support/control_center.py`): no test calls Claude or deploys. What only a browser can tell is in `tests/browser/test_control_center.py`

## HTML Page Gotchas

- One document, three themes (`markup`, `blueprint`, `squares`; the ids are public, readers share `?theme=<id>`). The markup is the same for all three: a theme restyles it under `:root[data-theme="<id>"]` in `_theme_<id>.css.j2` and adds effects in `_theme_<id>.js.j2`, and never adds markup, hides content or moves a section. Jinja renders the default theme; `_cv_theme_choice.js.j2`, in the head before the stylesheet, may pick another
- The page must read without script: never hide content in CSS for script to reveal. The only `hidden` element is the trail's tools, which script runs
- The sections come in the one order every format shares (see Section Order). A section the data leaves empty has no tile
- Every tile, role and project is an "entry" (`.entry` with `data-level` 1 to 3): its heading and highlights on its face, the rest in a native `<details>` whose `<summary>` says what the panel holds. Headings stay outside the summary, which `aria-labelledby` names by the heading. An entry with nothing more to show has no `<details>`
- The page writes nothing of its own. Facts, highlights, key figures and labels are picked from the data by rules in `render/html_intro.py`, `html_overview.py`, `html_timeline.py`, `html_panels.py` and `html_text.py`; composition and JSON-LD stay in `html_context.py`. JSON-LD repeats only what the page shows
- No clock: "years since the first role" appears only when the release tag is a calendar tag
- `mark_figures` escapes an outcome and then wraps its figures in `<span class="figure">`. Apply it only where a number is an outcome
- The page loads nothing from another origin. Scripts and fonts live in `deploy/site/static/assets/` under versioned paths and are named by relative address, so the copy the MCP server returns, the release asset and a file opened from disk find none of them and must still work in full. Scripts are registered in `render/html_themes.py` and fetched only when the active theme's effects ask for them
- The engine (`_cv_scripts.js.j2`) is shared by the three themes and owns everything that moves the page. Opening or closing a panel is a FLIP played with the Web Animations API: each entry is measured before and after, then moved with a `transform` and cut with a `clip-path`, with no inline style and no library. Closing plays before the panel closes, so `details.open` is still true meanwhile: script asks `isOpen()`. The Flip plugin held the page for up to 750 ms a click and is not coming back
- The engine also keeps the reader's place: the control of a panel stays under the hand, and what was being read stays put through Open all, Close all, Change look and a reload. A theme adds no scroll handling and no `overflow-anchor` rule, and lays the trail out so that the path, the count and the status message can come and go without moving a button or changing the trail's height
- A comment in the page's CSS and script partials is written `/*{# ... #}*/`, so its text never reaches the page. The rendered page is then stripped of indentation, blank lines and empty comment markers (`_without_template_layout`): nothing may depend on whitespace in the rendered CSS or script
- Some rules leave a thing out so that it is not said twice or half-said: a publication's date when its venue states it, a degree's field when its title names it, and skill levels unless every line has one
- Themes are wrapped in `@media screen`, so print gets only the base layer and `_cv_print.css.j2`. The base layer sits in `@layer base`: any theme rule wins over it
- A theme declares its colors as hex tokens. `--ink*` and `--accent` must keep 4.5:1 on `--ground` and every `--surface*`, and `--on-<name>` on `--<name>`: `tests/test_html_themes.py` computes it from the tokens
- Two suites read the page. The unit tests read the rendered page as text, not the templates (`tests/support/html_page.py`, `html_styles.py`), and read scripts as text only. What only a browser can tell (the choice of look, disclosure, addresses, the reader's place, the trail, what a click costs in layouts, print, sideways scroll, axe) is in `tests/browser/`. A change to the engine or to a theme is not checked until those have run
- A browser test never waits for a length of time: `come_to_rest()` in `tests/browser/reader.py` waits for what the page says about itself (`data-morphing`, `data-settling`, running animations, fonts, a still scroll). A new effect that the page does not announce in one of those ways will make tests read it mid-flight
- `deploy/site/settings/config.toml` sends `Cache-Control: no-cache` for HTML and a one-year immutable lifetime for `assets/**`, so a release reaches returning visitors on their next visit and a vendored file is fetched once

## Feedback Ledger

`FEEDBACK.md` records friction observed while building this project on Wasmer. Each entry targets Wasmer's engineers and their agents with exact versions, verbatim output, and proposed fixes. Entries are filed as upstream issues in `wasmerio/anybuild`, `wasmerio/wasmer`, etc., per their contribution structure.

For deployment and release details, see `README_DEV.md` and `RELEASE_PROCESS.md`.

## Important Notes

- The CV contains real professional information — handle appropriately
- CV data is source-controlled in the `cv` repository, not here
- All Wasmer Edge deployments and operations are first-class, documented paths — no render.com fallback
