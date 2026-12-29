---
id: dec-012
draft_id: dec-draft-7c2e91ab
title: Publish a two-page CV whose content is a list of picks in the data repository
status: accepted
category: architectural
date: 2026-12-29
summary: `cv-data/two-page.yaml` names what the short CV says by entry id and opening words; the forge resolves it against the resume, lays it out in Typst and compiles it at the largest type that fits two pages. Any pick that matches nothing is an error.
tags: [rendering, typst, two-page, data-layer, release]
made_by: fperezsorrosal
agent_type: orchestrator
branch: feat/footer-links-cv-data
pipeline_tier: lightweight
affected_files:
  - src/cv_forge/models/two_page.py
  - src/cv_forge/render/two_page/content.py
  - src/cv_forge/render/two_page/cv.typ
  - src/cv_forge/cli/two_page_pdf.py
  - .github/workflows/publish.yml
---

## Context

The full PDF has 11 pages. A recruiter wants two, and the short one must not say anything the data does not.

## Decision

- **The choice is data.** Which statements go in, in which order and with which emphasis, lives in the `cv` repository beside the resume. Only the summary is written there.
- **A statement is named by its opening words**, not by its position: a new achievement above it does not silently print another one. A pick, keyword or emphasis phrase that matches nothing fails `validate` and `render`.
- **The layout reads JSON**, so data text is never parsed as Typst and needs no escaping.
- **The type size is fitted**, between 8.65 and 9.96 pt. Content that needs less is refused.
- **An optional ninth asset.** A tag from before the file existed still republishes, without the short PDF.
- **Tailored CVs stay out.** Versions for one job offer are private and never enter either public repository.

## Considered Options

- *A copy of the sentences in the short CV's file*: simpler to read, but the two copies drift apart. Rejected.
- *Reusing `TailoringSpec`*: it orders sections and drops entries, and cannot pick one statement of a project or fit pages. Rejected.
- *Compiling on the server*: Edge has no Typst, and one file per release is enough. Rejected.

## Consequences

Rewording a sentence in the resume may break its pick; the error names it. The repository and the server image carry 3.3 MB of fonts, so that the PDF is the same on every machine.
