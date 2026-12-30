---
id: dec-013
draft_id: dec-draft-be5e0701
title: Tailor CVs in a local control center where an agent proposes and the person decides
status: accepted
category: architectural
date: 2026-12-30
summary: "`cv-forge control` is a third driver: a local web page where the person talks with an agent that adapts the two-page CV to one job offer. The agent can only pick what the CV data says, through three tools that reach no file and no network. Approving, saving and publishing are clicks of the person."
tags: [control-center, agent, tailoring, privacy, wasmer, local-first]
made_by: fperezsorrosal
agent_type: orchestrator
branch: worktree-control-center
pipeline_tier: full
dissent: "A chat in Claude Code with the existing `cv-tailoring` skill already makes a tailored CV, with no server, no page and no new dependency to maintain."
affected_files:
  - src/cv_forge/control
  - src/cv_forge/typeset/two_page.py
  - src/cv_forge/render/two_page
  - src/cv_forge/models/two_page.py
  - src/cv_forge/cli/main.py
  - pyproject.toml
---

## Context

Adapting the CV to an offer was a conversation in a terminal that left loose files behind. The owner wants one place to read an offer, adapt the CV by talking, see the pages, and send a PDF or a link. Three things make it delicate: a CV must not claim what the data does not say, a tailored CV is private while both repositories are public, and an offer is text written by strangers that an agent will read.

## Decision

- **A third driver, `control/`**, beside `mcp` and `cli`. The public server and page do not know it exists. Its one new package is optional: it is installed in the `control` and `dev` environments and never reaches the server image.
- **A tailored CV is a set of picks, not a text.** Statements are named by entry and by a digest of their words. The only new words are the summary, and each sentence names what it rests on; a figure that its sources do not hold is refused. New sentences of the agent also need the person's tick before the version can be approved.
- **One gate for both.** Person and agent change an offer through `Board`, which checks the edit, saves a new version and never overwrites one. An edit is made on a named version, so an edit on an old one is refused, not merged.
- **The agent has three tools**: read the offer, write the CV, propose how to hand it over. It has no shell, no file and no network, so an instruction hidden in an offer has nothing to use.
- **The person's own Claude login runs it**, on their machine. The agent sits behind a small port (`agent/port.py`), so another one can take its place.
- **Private data lives outside the repositories**, in `~/.cv-forge/control`, readable by its owner only.
- **Each link is a Wasmer app of its own**, named `cv-...`. A private one has a name and a path that cannot be guessed and asks not to be indexed. The name is checked before it is recorded, because withdrawing deletes the app that is recorded.

## Considered Options

- *Pages in the public MCP server*: one deployment, but it would put private offers and an agent behind a public address. Rejected.
- *`TailoringSpec`, which the MCP tools use*: it orders sections and drops entries; it cannot pick one statement or fit two pages. Rejected.
- *Letting the agent write free text and checking it afterwards*: more fluent, but nothing can check a sentence that names no source. Rejected, except for the summary, where sources are required.
- *A web framework with a build step*: the page is six small views that change when the server says so. Plain modules need no toolchain. Rejected.

## Consequences

A claim that is not in the CV data has to be added there first; the agent says so instead of writing it. Two layouts, Typst and LaTeX, now have to print the same content. A login of a person may run this for that person only: hosting it, or opening it to others, needs an API key and a sign-in. Deleting an app does not prove that every copy of a page is gone.

## Disconfirmation

- **Falsifier**: the owner goes back to the terminal for real applications, or the approved versions show claims that had to be corrected after they were sent.
- **Steelmanned runner-up**: the `cv-tailoring` skill in Claude Code. It needs no new code and gains every improvement of the client. It loses on what this is for: seeing the pages while talking, keeping versions, and a person's click before anything leaves the machine.
- **Reversal trigger**: the client offers a page beside the chat with typed actions and approval, or the terms for using one's own login in one's own tool change.
