# Release Process

This document describes the release workflows for both the `cv-forge` machinery repository and the `cv` data repository.

## cv-forge Release (SemVer)

The `cv-forge` repository uses **Semantic Versioning** (SemVer). Releases are driven by `scripts/release.sh` and tagged on the `main` branch.

### Quick Start

```bash
scripts/release.sh patch          # 0.0.5 -> 0.0.6
scripts/release.sh minor          # 0.0.5 -> 0.1.0
scripts/release.sh major          # 0.0.5 -> 1.0.0
scripts/release.sh 1.2.3          # explicit version
scripts/release.sh patch --dry-run # preview only
```

### What `release.sh` Does

1. **Validates** the working tree is clean
2. **Bumps** `pyproject.toml`'s `[project].version`
3. **Propagates** the version into `src/cv_forge/__init__.py`, both `plugin.json` files (consumer + maintainer plugins), `server.json` (the MCP registry listing) and `pixi.lock`
4. **Commits** the version changes
5. **Tags** the commit as `v<version>` (e.g., `v0.0.6`)
6. **Re-points** the moving `v<MAJOR>` alias (e.g., `v0`) to the new tag
7. **Pushes** the commit and tags to `origin`

The push to `origin` **triggers** `.github/workflows/deploy-mcp.yml`, which:
- Builds the MCP server and deploys it to the `fps-cv-mcp` app on Wasmer Edge
- Checks the new version live, and goes back to the one before if it fails
- Lists the version in the MCP registry

Run it with `--dry-run` first: it prints every change and command, through the same code that does them.

### Deploy-MCP Workflow

When a full version tag (`vX.Y.Z`) is pushed, `.github/workflows/deploy-mcp.yml` automatically:

1. Checks out the code at that tag
2. Validates the WASIX dependency ceilings via `scripts/check_wasix_ceilings.py`
3. Uses `anybuild` to build a Wasmer-compatible bundle (same `scripts/deploy.sh` path as the manual flow)
4. Uploads the bundle to Wasmer Edge app `fps-cv-mcp`
5. Polls `/healthz` to verify the server is live
6. Reports success or failure
7. Publishes `server.json` to the official MCP registry as `io.github.francisco-perez-sorrosal/cv` and marks the earlier versions deprecated (job `registry`)

The registry job needs no secret: `mcp-publisher login github-oidc` uses the workflow's own identity. The listing holds the server's address, not a copy of the CV, so publishing a new CV does not require a new listing. Check it with:

```bash
curl -s "https://registry.modelcontextprotocol.io/v0.1/servers/io.github.francisco-perez-sorrosal%2Fcv/versions/latest"
```

**Requirements:**
- `WASMER_TOKEN` secret must be set in this repo's GitHub Settings > Secrets and variables > Actions

**Critical: setup-wasmer version format**
The workflow uses `wasmerio/setup-wasmer@v3.1` with `version: 'v7.4.1'` (with the `v` prefix). The action passes the version string to the installer, which downloads from GitHub releases using that exact tag. Without the `v` prefix, the download 404s and the action exits 0 with nothing installed — so the version field must include the `v`. This is not documented in the action's `action.yml`; see `FEEDBACK.md: F-005, F-008` for the upstream issue.

### Publish Workflow: LaTeX and PDF Generation

The reusable publish workflow (`.github/workflows/publish.yml`, invoked by the `cv` repository) renders the CV to PDF using TinyTeX on a clean `ubuntu-latest` runner. The workflow installs a curated set of TeX Live packages via `tlmgr`:

**Required TeX packages (installed by CI):**
- Core: `moderncv`, `geometry`, `babel`, `babel-english`, `xcolor`
- Fonts: `fontawesome6`, `fontawesome5`, `academicons`, `marvosym`, `lmodern` (collection-fontsrecommended), `multirow`, `arydshln`
- Collections: `collection-fontsrecommended` (required fonts), `collection-pictures` (pgf/tikz for moderncv), `collection-latexrecommended` (microtype, fancyhdr)
- Utilities: `enumitem`, `multibib`, `amsfonts`, `hyperref`, `etoolbox`, `biblatex`, `biber`, `latexmk`, `collection-latex`

**Why this set matters:** MacTeX and TinyTeX diverged between 2024 and 2026. The templates use hardcoded LaTeX macros from `moderncv`, which now requires `fontawesome6` instead of the older `fontawesome5`. The full set makes a local PDF (MacTeX) and the one of CI (TinyTeX) come out the same; compare their page count and `pdftotext` output when the set changes.

**Rendering step:** The publish workflow runs `cv-forge render --release-tag <ref>` through `pixi run --manifest-path cv-forge/pyproject.toml`, with absolute paths (`$GITHUB_WORKSPACE`) for data and output directories, since `--manifest-path` changes the working directory. The `--release-tag` parameter embeds the pushed ref into the HTML output's `<meta name="cv-release-tag" content="...">` and footer; the workflow then checks that the live site carries the same tag.

### Release Assets

The publish workflow (in the `cv` repository) generates nine stable assets under `releases/latest/download/`:

| Asset | Format | Purpose |
|-------|--------|---------|
| `FranciscoPerezSorrosal_CV_2pages.pdf` | PDF | The two-page CV, linked first on the site |
| `FranciscoPerezSorrosal_CV.pdf` | PDF | The full CV |
| `FranciscoPerezSorrosal_CV.html` | HTML | The web page |
| `FranciscoPerezSorrosal_CV.md` | Markdown | Full CV for AI consumption |
| `FranciscoPerezSorrosal_CV.tex` | LaTeX (moderncv) | Full CV for local compilation |
| `FranciscoPerezSorrosal_CV.typ` | Typst (moderner-cv) | Full CV for local compilation |
| `resume.yaml`, `resume-semantics.yaml` | YAML | The data, as the MCP server reads it |
| `release.json` | JSON | Release metadata and asset manifest |

These assets are **stable and version-free** — they are always available under `releases/latest/download/`.

## Republishing an Existing Release

To re-run the publish workflow without creating a new tag (for example, if the render output changed but the CV data did not):

```bash
gh workflow run publish.yml \
  --repo francisco-perez-sorrosal/cv \
  -f tag=2026.09.14
```

Or via the GitHub Actions UI:
1. Open Actions → Publish CV workflow
2. Click "Run workflow" (top right)
3. Enter the tag in the `tag` field
4. Click "Run workflow"

**What happens:**
- The reusable workflow runs again at the exact same tag
- Release assets are regenerated and uploaded with `--clobber` (overwrites existing files)
- The HTML site is redeployed
- The MCP server changes nothing: it renders with its own templates, and a PDF it has fetched for that tag stays until the instance restarts

This is useful when templates change (and hence PDF/HTML output changes) without data edits. All assets remain at the same version-free URL (`releases/latest/download/<name>`).

## cv (Data) Repository Release (CalVer)

The `cv` data repository uses **Calendar Versioning** (CalVer: `YYYY.MM.DD`). Releases are triggered by pushing a CalVer tag from the data repo.

### Workflow

Before tagging, update the citation counts and patent statuses, review the diff and commit it in the `cv` repo. Publishing renders the data as it is in the tag: the workflow does not look anything up.

```bash
pixi run cv-forge update-data --data-dir ../cv/cv-data
```

1. **Tag a release in the `cv` repo:**
   ```bash
   git tag 2026.09.14
   git push origin 2026.09.14
   ```

2. **This triggers `cv`'s `.github/workflows/publish.yml`:**
   ```yaml
   on:
     push:
       tags:
         - '[0-9][0-9][0-9][0-9].[0-9][0-9].[0-9][0-9]*'  # CalVer pattern
   ```

3. **`publish.yml` calls the reusable workflow from `cv-forge`:**
   ```yaml
   uses: francisco-perez-sorrosal/cv-forge/.github/workflows/publish.yml@v1
   with:
     ref: ${{ inputs.tag || github.ref_name }}
   secrets:
     WASMER_TOKEN: ${{ secrets.WASMER_TOKEN }}
   ```

4. **The reusable workflow (in `cv-forge`):**
   - Checks out both `cv` and `cv-forge` repos at the specified refs
   - Runs `cv-forge render --release-tag <ref>` against `cv-data/` — the tag is embedded in the HTML output's `<meta name="cv-release-tag" content="<ref>">` and footer line
   - Compiles the PDF with `latexmk`
   - Builds `release.json` with asset hashes and URLs
   - Uploads the nine assets to the GitHub Release
   - Deploys the HTML site to Wasmer static site app `fps-cv`
   - Verifies the site is live by fetching `/` and asserting the `cv-release-tag` meta tag carries the pushed ref
   - Fails unless all steps succeed

### Cross-Repo Contract

| Artifact | Owner | Coupling |
|----------|-------|----------|
| `publish.yml@v1` | `cv-forge` | `cv` pins this at `@v1` (moving tag), exact version auto-resolves |
| `schemas/*.schema.json` | `cv-forge` generates, `cv` mirrors | `cv` CI validates against a local copy (via raw HTTP fetch) |
| GitHub Release assets | Generated by `cv`'s publish workflow | Served from `releases/latest/download/`; consumed by MCP server |

No credentials cross the repo boundary:
- `cv` publishes under its own `GITHUB_TOKEN` (provided automatically by GitHub Actions)
- `cv-forge` has its own `WASMER_TOKEN` for Wasmer deployments
- Schema drift is detected by `cv` CI, not prevented — a malformed update can be reverted by opening a PR with the correct schema

## Rollback

### cv-forge Rollback

A version that fails its live check is taken back by `deploy-mcp.yml` itself. For one that passed and is bad all the same, two things may need to go back, each on its own:

1. **The MCP server:** activate the version before.
   ```bash
   wasmer app version list --all francisco-perez-sorrosal/fps-cv-mcp
   wasmer app version activate <id>
   ```

2. **What `cv` publishes with, and the plugins:** point the alias to the release before.
   ```bash
   git tag -f v1 v1.0.9
   git push -f origin v1
   ```

Then fix it and release again. A released tag stays where it is: the MCP registry does not take the same version twice.

### cv (Data) Rollback

If a CV release is bad, revert the commit that brought the bad data in and publish again under the next free tag of the day:

```bash
git revert <commit> && git push origin main
git tag 2026.09.14.1
git push origin 2026.09.14.1
```

The new release becomes the latest, so the site, the download links and the MCP server all move to it.

### Tag Triggers Summary

| Tag pattern | Repository | Workflow triggered | Result |
|-------------|------------|-------------------|--------|
| `vX.Y.Z` (SemVer) | `cv-forge` | `.github/workflows/deploy-mcp.yml` | Builds and deploys the MCP server to `fps-cv-mcp` Wasmer app, then updates the MCP registry listing |
| `v<MAJOR>` alias | `cv-forge` | None | Points to the latest `vX.Y.Z` release, for those who follow it |
| `YYYY.MM.DD[.N]` (CalVer) | `cv` | `.github/workflows/publish.yml` (calls `cv-forge`'s reusable workflow) | Renders CV in all formats, publishes nine release assets, deploys HTML to `fps-cv` Wasmer app |

**Note:** Two things follow the `v1` alias: `cv`'s publish workflow, which calls `publish.yml@v1`, and the marketplace, which installs both plugins from it. The deployed server does not.

## Verifying a Deployment

After a release, verify the MCP server is live:

```bash
# Check the health endpoint
curl -s https://fps-cv-mcp.wasmer.app/healthz | jq .

# Expected response:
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

Verify the static HTML site:

```bash
curl -s https://fps-cv.wasmer.app/ | head -20
```

Verify GitHub Release assets are present:

```bash
curl -I https://github.com/francisco-perez-sorrosal/cv/releases/latest/download/FranciscoPerezSorrosal_CV.pdf
```

## Troubleshooting

### Release Fails with "working tree not clean"

```bash
git status
git stash push -u -m "temp-wip"
scripts/release.sh patch
git stash pop
```

### Release Tags But Doesn't Push

```bash
git push origin main
git push origin v0.0.6 v0
```

### Deploy-MCP Fails

1. Open the GitHub Actions tab for this repo
2. Click on the failed run
3. Check the `deploy` job for WASIX ceiling violations or `anybuild` errors
4. See `FEEDBACK.md` for known Wasmer issues

### Publish Fails at "Install LaTeX packages"

`tlmgr: Terminating; please see warning above!` under "tlmgr itself needs to be updated" means the TeX Live package repository has published a newer `tlmgr` than the one TinyTeX installed. The step runs `tlmgr update --self` before it installs anything, so this should not happen; if it does, the self-update itself failed and its output is just above. The publish stops before rendering, so no release is created and the site is not touched: once fixed, start a new run for the same tag with `gh workflow run publish.yml --repo francisco-perez-sorrosal/cv -f tag=<tag>`, so that it picks up the fixed workflow through `@v1`.

### HTML Site Doesn't Update After Publish

The static site app (`fps-cv`) is deployed via the reusable `publish.yml` workflow, not by `deploy-mcp.yml`. Verify:
1. The `cv` repo's publish workflow completed (check Actions tab)
2. The reusable workflow was invoked with `deploy-site: true`
3. Run `curl https://fps-cv.wasmer.app/` to see if the content is fresh

For additional support, see `FEEDBACK.md` for known issues and friction reports.
