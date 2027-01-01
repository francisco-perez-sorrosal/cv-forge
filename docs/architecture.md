# Architecture Guide

<!-- Developer navigation guide. Every component name and file path in this document has been
     verified against the codebase. Only components that exist on disk are included.
     For design rationale and architectural evolution, see .ai-state/DESIGN.md.
     Maintained by pipeline agents: created by systems-architect, updated by implementer,
     verified by doc-engineer at pipeline checkpoints. -->

> **M1 restructuring complete.** This guide describes the code **as it exists on disk today** in `cv-forge`. The split into a data-only `cv` repo and this machinery repo is complete in code; repository creation and cutover are pending. For design rationale and future-planned components, see [`.ai-state/DESIGN.md`](../.ai-state/DESIGN.md).

## 1. Overview

| Attribute | Value |
|-----------|-------|
| **System** | cv-forge |
| **Type** | MCP server + document renderer + CLI + two Claude Code plugins |
| **Language / Framework** | Python 3.13 / `mcp` 2.x (`MCPServer`), Jinja2, Pydantic v2 |
| **Architecture pattern** | Layered package: `models` and `render` know nothing about paths or the network; `data` owns both; `mcp`, `cli` and `control` are the three drivers |
| **Last verified against code** | 2027-01-01 |

The CV *data* lives in a separate `cv` repository. This codebase provides: an MCP server that serves CV content from GitHub Release assets (markdown, PDF, LaTeX, HTML, Typst, JSON) via 16 tools and 17 resource addresses; a CLI for rendering, validation, and local development; a control center that tailors the CV to a job offer; two Claude Code plugins (consumer-facing and maintainer-facing); and publishing/deployment workflows.

## 2. System Context

![System Context (L0) as built — an MCP client and a developer use the cv_forge package; the cv plugin points to its deployed server; the package fetches the cv GitHub Releases and reads a local cv-data directory](diagrams/architecture/rendered/context.svg)

<details>
<summary>Diagram source: <code>docs/diagrams/architecture/src/architecture.c4</code></summary>

Regenerate with:

```
likec4 gen d2 docs/diagrams/architecture/src -o docs/diagrams/architecture/rendered/
d2 docs/diagrams/architecture/rendered/context.d2    docs/diagrams/architecture/rendered/context.svg
d2 docs/diagrams/architecture/rendered/components.d2 docs/diagrams/architecture/rendered/components.svg
```

</details>

> **Component detail:** [Components](#3-components)

## 3. Components

![Components (L1) as built — inside cv_forge, cli opens mcp and control; mcp, cli and control get their data from data-boundary, the only component that touches the releases and the cv-data directory; it parses into models and builds the data-store that render reads; typeset sets the pages](diagrams/architecture/rendered/components.svg)

<!-- aac:generated source=docs/diagrams/architecture/src/architecture.c4 view=components last-regen=2027-01-01 -->

### 3a. Structural components

| Component | Responsibility | Key Files |
|-----------|---------------|-----------|
| models | Pydantic definitions of the resume hierarchy (`Resume`, `WorkEntry`, `Project`, `Publication`, …), the semantic overlay (`SemanticOverlay`, `Topic`, `Relationship`, `SkillProficiency`) the tailoring spec (`TailoringSpec`, `SectionDirective`, `EntryEmphasis`) and the picks of the two-page CV (`TwoPageSpec`). All share `CvModel`, which takes a field by its name or its alias. `validation.py` checks what one model cannot see alone: that every id named exists. | `src/cv_forge/models/{base,resume,semantics,tailoring,two_page,validation}.py` |
| data-store | `ResumeStore`: read-only queries over a parsed `Resume` and `SemanticOverlay` — the entry index, entries by topic, and a warning for overlay ids the resume does not have. It reads no file: `data-boundary` parses the data it is given. | `src/cv_forge/data/store.py` |
| data-boundary | `CvDataSnapshot.parse()` (the one constructor that accepts raw bytes), the `LocalDir`/`ReleaseAssets`/`BakedSnapshot` origin sum type, `ReleaseManifest`/`AssetEntry`/`ArtifactUnavailable` (the `release.json` wire format, as Pydantic models), and `load_local_dir`. `CvDataProvider` is the one mutable holder of the current snapshot and of its `Pinned`/`Fresh`/`Stale` refresh state; it reads releases through the `ReleaseFetcher` protocol, which `GitHubReleaseFetcher` implements. `bootstrap.py` builds the provider from the environment for both drivers. | `src/cv_forge/data/{snapshot,release,local,provider,bootstrap}.py` |
| render | Jinja2 renderers for markdown, LaTeX (moderncv), HTML (self-contained, interactive) and Typst (moderner-cv), plus the tailored LaTeX and Typst variants, and the per-section markdown split. `renderers.py` holds what callers use, `context.py` what every template is given, `environment.py` one Jinja environment for each format. The web page has modules of its own: `html_context.py` puts it together from `html_intro`, `html_overview`, `html_timeline`, `html_panels` and `html_text`. | `src/cv_forge/render/{renderers,context,environment,sections,contact}.py`, `src/cv_forge/render/html_*.py`, `src/cv_forge/render/templates/` |
| mcp | The shared `MCPServer` instance (`mcp` 2.x), the ASGI app factory + lifespan (`app.py`, builds the app on a `CvDataProvider`, exposes `GET /healthz` and imports the tool and resource modules, which registers them), 17 `fps-cv://` addresses (12 resources and 5 templates), and 16 tools split across data, query, semantic and summarize modules. `formats.py` lists the formats with their templates, `answers.py` holds what tools and resources both say. | `src/cv_forge/mcp/{server,app,resources,formats,answers}.py`, `tools/{data,query,semantic,summarize}.py` |
| cli | The `cv-forge` console script: `render` (writes to `-o <dir>`, `-f pdf` compiles with `latexmk` in a scratch dir, `--release-tag` embeds a tag in HTML output only), `validate` (schema + cross-reference findings, exit 3 on any finding), `update-data` (citation counts and patent statuses from the public record, through `data/public_record.py` and `data/update.py`), `export-schemas` (`--check` exits 4 on drift), `fetch-snapshot` (downloads the three release-tracked files), `serve` (`--transport stdio\|http`, local MCP server), `control` (the control center). `--json` emits a machine-readable envelope, with a `sha256` per output where files are written. Each subcommand is a module with `add_to` (its options) and `run`; `main.py` only puts them together, `command.py` holds what every command is made of, and `output.py` how they speak and fail. | `src/cv_forge/cli/` |
| typeset | Sets the two-page CV with `typst` or LaTeX: finds the largest type that fits two pages and returns the PDF, a picture of each page and a zip of the source. | `src/cv_forge/typeset/two_page.py` |
| control | The control center, a local web app. `Board` holds every rule about an offer; `Store` keeps offers, versions and conversations in SQLite; `Press` makes the pages; `Turns` runs the agent; `Publishing` puts an approved CV on Wasmer; `finder/` holds the offers found and their reading, `gaps/` what they ask for and the CV data does not show. The agent sits behind `agent/port.py`, the browser behind `web/`. Installed only with the `control` extra. | `src/cv_forge/control/{board,store,tailored,catalogue,press,turns,publishing,links,view,launch}.py`, `control/agent/`, `control/finder/`, `control/gaps/`, `control/web/` |

### 3b. Capabilities

| Capability | Responsibility | Key Files |
|-----------|---------------|-----------|
| Job-targeted tailoring | Reorder sections, filter or de-emphasise entries and override the profile summary for a specific job description, rendering to LaTeX or Typst for compilation. Driven by the `cv-tailoring` skill through `get_tailored_cv`. | `models/tailoring.py`, `render/renderers.py`, `mcp/tools/data.py`, `render/context.py` |
| Tailoring by conversation | One job offer gets a two-page CV of its own: the agent picks from the CV data, the person approves, and the result is a PDF, its source or a page behind a link. | `control/board.py`, `control/agent/tools.py`, `render/two_page/`, `typeset/two_page.py` |
| Recurring gaps | The gaps of all matched offers under one topic each, with what closing one would add to every match, and the person's answer to it. Leads back to the CV data through a request they paste into Claude Code. | `control/gaps/{topic,ledger,sorter,view}.py`, `control/match.py`, `control/agent/errand.py` |
| Semantic enrichment | Topic taxonomy, cross-entry relationships and skill proficiency layered over the structured resume, surfaced through the query tools and through enriched markdown, HTML and Typst renders. | `models/semantics.py`, `data/store.py`, `mcp/tools/semantic.py` |

<!-- aac:end -->

## 4. Interfaces

| Interface | Type | Provider | Consumer(s) | Contract |
|-----------|------|----------|-------------|----------|
| `fps-cv://*` | MCP resources | mcp | MCP clients | 17 addresses: rendered output (`pdf`, `md`, `md/sections{,/{name}}`, `latex`, `html`, `typst`), structured JSON (`resume`, `resume/entry/{id}`, `semantics`, `semantics/{entry_id}`, `taxonomy`), introspection (`schema/resume`, `schema/semantics`, `templates`, `templates/{format_id}`) and `links/{name}` |
| MCP tools | MCP tools | mcp | MCP clients | 16 tools: `get_cv`, `get_cv_sections`, `list_cv_sections`, `get_link`, `list_links`, `get_cv_pdf_link`, `get_google_scholar_link`, `get_tailored_cv`, `query_work`, `get_entry`, `list_entry_ids`, `query_by_topic`, `get_relationships`, `get_skill_profile`, `get_entry_context`, `summarize_cv` |
| `ResumeStore` | Python API | data-store | render, mcp, cli | `ResumeStore(resume, semantics)` plus read-only query methods |
| `render_*` | Python API | render | mcp, cli | `render_markdown`, `render_latex`, `render_html`, `render_typst`, `render_tailored_latex`, `render_tailored_typst`, `render_sections`, `get_section`, `section_names` — all take a store and return a string |
| `CV_DATA_DIR` | Environment variable | data-boundary | deployment, tests | When set, pins `CvDataProvider` to a local directory (`refresh_state: pinned`, no release fetch); unset means fetch-from-release with a baked-snapshot fallback |
| Plugin MCP declaration | JSON | cv plugin | Claude Code | `plugins/cv/.claude-plugin/plugin.json` declares `fps_cv_mcp` as a native HTTP endpoint |

## 5. Data Flow

Data flows are diagrammed in [`.ai-state/DESIGN.md` §5](../.ai-state/DESIGN.md#5-data-flow) (release-sourced, refreshed in the background), which is now also the flow as built.

To trace it, start at `src/cv_forge/data/bootstrap.py::build_provider_from_env`: it resolves `CV_DATA_DIR` (pins to a local directory, no fetch) or falls through to a `GitHubReleaseFetcher` against `CV_RELEASE_REPO` with a baked-snapshot fallback (`CV_BAKED_DIR`), producing one `CvDataProvider`. Both drivers construct it the same way — the Edge entrypoint's ASGI factory (`mcp/app.py::create_app`) binds it to `app.state` and starts the refresh loop in its lifespan; `cli/serve.py` binds it for the local `stdio`/`http` server. `mcp/app.py` imports `resources` and the tool modules, which is what activates the `@mcp.tool` and `@mcp.resource` decorators: a new tool module is added to that import.

**One turn of the control center.** `web/app.py` takes the person's message and answers at once. `turns.py::Turns` gives the agent the message, the state of the offer and three tools. A tool calls `Board`, which checks the edit, saves a version and rings `Bell`. Every open page hears the bell and is sent the parts of `view.py` that changed; it then asks for the pages of the new version, which `Press` sets.

## 6. Dependencies

External dependencies, versions, and criticality classifications are listed in [`.ai-state/DESIGN.md` §6](../.ai-state/DESIGN.md#6-dependencies). The declared runtime set in `pyproject.toml` is `mcp>=2.2,<3`, `loguru>=0.7.3,<0.8`, `pyyaml>=6.0,<7.0`, `jinja2>=3.1,<4` and `pydantic>=2.12,<2.13.5` (WASIX `pydantic-core` ceiling — see `scripts/check_wasix_ceilings.py`); `httpx2` (the release fetcher's HTTP client) is declared too, because the code imports it directly.

## 7. Constraints

System constraints (performance, compatibility, technical, security) are listed in [`.ai-state/DESIGN.md` §7](../.ai-state/DESIGN.md#7-constraints). The ones that bind day-to-day development here:

- Run tests with `pixi run -e dev python -m pytest` — the `-e dev` flag matters, because a `pyenv` shim can intercept a bare `pytest`.
- `{% raw %}` blocks in the LaTeX and Typst templates protect native syntax from Jinja2 and process independently inside `{% include %}`. LaTeX commands containing `{#N}` must be inside a raw block, because `{#` opens a Jinja2 comment.
- Every LaTeX render is made with `enrich=False`; semantic enrichment applies to markdown, HTML and Typst only.

## 8. Decisions

<!-- aac:authored owner=systems-architect last-reviewed=2026-09-13 -->

Architectural decisions are recorded as ADRs in [`.ai-state/decisions/`](../.ai-state/decisions/). The canonical, auto-generated cross-reference is `DECISIONS_INDEX.md`, regenerated at finalize; in-flight fragments live under [`decisions/drafts/`](../.ai-state/decisions/drafts/). For design-target rationale, see [`.ai-state/DESIGN.md`](../.ai-state/DESIGN.md) — this developer guide intentionally does not summarize decisions inline.

<!-- aac:end -->
