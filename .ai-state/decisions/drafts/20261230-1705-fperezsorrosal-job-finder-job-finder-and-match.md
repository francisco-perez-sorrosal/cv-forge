---
id: dec-draft-7c41e9a2
title: Find offers on company job boards and show each match as wires, words and one figure
status: proposed
category: architectural
date: 2026-12-30
summary: "The control center asks the public job boards of a watchlist, lets the agent read the offers the person chooses, and draws what is asked against the work that shows it. One figure sums the match up; code works it out from the reading, the agent is never asked for it."
tags: [control-center, job-finder, matching, privacy]
made_by: fperezsorrosal
agent_type: orchestrator
branch: job-finder
pipeline_tier: full
affected_files:
  - src/cv_forge/control/finder
  - src/cv_forge/control/match.py
  - src/cv_forge/control/match_view.py
  - src/cv_forge/control/exhibits.py
  - src/cv_forge/control/web/static/js/match.js
  - src/cv_forge/control/web/static/js/find.js
---

## Context

The control center could answer an offer but not find one, and a reading was a list the person had to compare with the CV in their head. The owner asked for a finder, for a visual match of what an offer asks with what the CV shows, and for a single figure that sums it up.

## Decision

- **Ask the companies' own boards** (Ashby, Greenhouse, Lever) through their public APIs. The person starts the first look and edits the watchlist. Answers are kept on disk, so a second look costs the boards little.
- **Two orders, kept apart.** Unread offers are ordered by the words they share with the CV, which costs nothing and is called that on the page. Only a reading by the agent makes a match.
- **The match is a drawing**: points asked on one side, work on the other, a wire for each piece of evidence, and a gap where there is none. Choosing a point shows their words beside the CV's.
- **One figure of 100**: covered counts one, partly a half, a gap nothing, and a required point counts double. It is a function of the recorded reading, so the same reading always gives the same figure and the person can check it.
- **`Shelf` guards the offers found** as `Board` guards the ones worked on. Taking an offer carries its reading to the desk.

## Considered Options

- *No figure, only counts in words*: the first choice, because a figure looks more exact than a reading is. The owner asked for one; the page says what it measures and that it is not a chance of getting the job.
- *A figure given by the agent*: it would change from one reading to the next with nothing to check it against. Rejected.
- *LinkedIn first*: more offers, but it refuses programs. Left for later, at a low rate and from guest pages only.

## Consequences

A few points between two offers mean nothing, since readings differ slightly. A company without one of the three boards is not found; its offers can still be pasted in.
