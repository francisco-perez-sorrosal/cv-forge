---
id: dec-009
draft_id: dec-draft-1764f6fd
title: One order of sections for every format, stated once, and one template per format
status: accepted
category: architectural
date: 2026-12-27
summary: The web page, the PDF and its LaTeX source, the Typst source and the Markdown print the CV's sections in one order, stated once in `render/sections.py`. Each template loops over the section names it is given, so a tailored CV goes through the same template as the full one and the separate tailored templates are gone.
tags: [rendering, templates, section-order, tailoring, single-source-of-truth]
made_by: fperezsorrosal
agent_type: orchestrator
branch: feat/one-section-order
pipeline_tier: lightweight
affected_files:
  - src/cv_forge/render/sections.py
  - src/cv_forge/render/renderers.py
  - src/cv_forge/render/html_overview.py
  - src/cv_forge/render/templates/cv.md.j2
  - src/cv_forge/render/templates/cv.tex.j2
  - src/cv_forge/render/templates/cv.typ.j2
  - tests/test_section_order.py
---

## Context

Each format held its own order of sections, as the sequence of blocks in its template. They had drifted: the web page, redesigned in December 2026, put research before patents, education before courses and activities before languages; the PDF, the Typst source and the Markdown kept the older order with each pair the other way round. Nothing tested the order of any document format, so the drift was invisible.

The owner asked on 2026-12-27 that everything follow the same order, and that the order make sense for a technical CV in AI and software engineering.

Looking at the templates showed a second problem behind the first. The tailored LaTeX and Typst templates were copies of the full ones, 215 and 226 lines, that differed only in looping over a list of section names and in an optional profile override. Rendered with every section in the full CV's order they produced the full CV, line for line.

## Decision

The order is stated once, in `cv_forge/render/sections.py`, as a tuple of sections each with its two public names: the `key` that is its id on the web page and the `name` the document formats, the MCP section tools and a tailoring spec call it by.

The order is: profile, experience, research, patents, skills, education, courses, leadership, activities, languages, interests. It reads as who this is, then the evidence (roles held, research published, inventions filed), then what they can do, then how they were formed, then how they work with people and the community, and the personal last. For a senior AI and software engineering profile the evidence is what a reader looks for first, and research output belongs with it, directly after industry experience.

No template holds a sequence. `cv.md.j2`, `cv.tex.j2` and `cv.typ.j2` loop over `included_sections` and print the section each name asks for; the web page builds its tiles in the order of the keys. The full CV passes every name in the stated order.

A tailored CV is the one exception to the order, by design, and no exception to the mechanism: its spec's sections and their order replace `included_sections`, and the same template prints it. `cv_tailored.tex.j2` and `cv_tailored.typ.j2` are deleted.

`tests/test_section_order.py` states the order in full and checks that each of the four formats follows it and that a tailored render follows its spec instead.

## Considered Options

**Reorder the blocks in each template and add a test.** The smallest diff. The order would then be stated in four templates and a test, and moving a section would mean five edits that the test only catches afterwards. Rejected: the request is an invariant, and an invariant that can be broken by editing one file is better made impossible to break.

**Keep the tailored templates and make only the full ones data-driven.** Leaves two files per format that must be changed together for every change to a section's body. Rejected once the outputs were shown to be identical.

**Use the PDF's order everywhere.** It was the older of the two and the one recruiters had seen. Rejected: it separated patents from the research they came out of and put short courses ahead of the degrees.

## Consequences

Output changed only in order. Verified on the real data: Markdown and Typst have the same lines before and after, the tailored LaTeX and Typst are identical byte for byte, and the LaTeX differs by two lines of BibTeX boilerplate (`\nocite{*}`, `\bibliographystyle{plain}`) that the full template had carried without a bibliography. The PDF compiles to the same ten pages.

Adding a section now takes an entry in `sections.py` and a branch in each of the three document templates and in the page's builders. A name in the list with no branch prints nothing, silently; the order test would catch a missing section only for the fixture's data.

The section names are public: MCP clients ask for sections by name and stored tailoring specs name them. They were not changed, and the two names a section has (page id and document name) still differ.

## Disconfirmation

**Falsifier.** A format needs an order of its own for a reason of its medium: a one-page PDF that must lead with skills, say, or a page whose first tile must be the one a visitor acts on. If that happens the order was never one fact and stating it once was a mistake of modelling, not of convenience.

**Steelmanned runner-up.** Reordering the blocks in each template and pinning the result with a test would have changed 30 lines instead of 600, left every template readable top to bottom as the document it prints, and kept the tailored templates free to diverge when a tailored CV needs a section laid out differently. A reader of `cv.tex.j2` today has to hold a loop and an eleven-branch chain in their head to see the document. The order test would still have caught drift. It lost because the two tailored templates had not diverged since they were written in February 2026 while costing a second edit for every change, and because the test would have caught drift only after someone made it.

**Reversal trigger.** The first time a section's body must differ between the full and the tailored document for more than a line, or a format is given its own order. Then split the template again, or give `sections.py` an order per format, and look at the tailoring mechanism first: it already carries an order per document.
