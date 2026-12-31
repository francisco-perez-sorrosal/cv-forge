---
id: dec-draft-7c41e9a2
title: Take an offer along one line of steps, from company job boards to an application
status: proposed
category: architectural
date: 2026-12-30
summary: "The control center asks the public job boards of a watchlist, lets the agent read the offers the person chooses, and draws what is asked against the work that shows it. One figure sums the match up; code works it out from the reading. Every offer stands at one step of a single line: find, match, tailor, send, applied."
tags: [control-center, job-finder, matching, privacy]
made_by: fperezsorrosal
agent_type: orchestrator
branch: job-finder
pipeline_tier: full
affected_files:
  - src/cv_forge/control/finder
  - src/cv_forge/control/pipeline.py
  - src/cv_forge/control/match.py
  - src/cv_forge/control/match_view.py
  - src/cv_forge/control/exhibits.py
  - src/cv_forge/control/web/static/js/match.js
  - src/cv_forge/control/web/static/js/find.js
  - src/cv_forge/control/web/static/js/line.js
  - src/cv_forge/control/web/static/js/wall.js
---

## Context

The control center could answer an offer but not find one, and a reading was a list the person had to compare with the CV in their head. The owner asked for a finder, for a visual match of what an offer asks with what the CV shows, and for a single figure that sums it up.

The first version put the finder beside the sheets that were there: a cover, a list of offers and a list of applications. The owner tried it and found that the cover and the list said the same, that an offer chosen in the finder went somewhere they then had to look for, and that nothing told how old an offer was or where it came from.

## Decision

- **Ask the companies' own boards** (Ashby, Greenhouse, Lever) through their public APIs. The person starts the first look and edits the watchlist. Answers are kept on disk, so a second look costs the boards little.
- **Two orders, kept apart.** Unread offers are ordered by the words they share with the CV, which costs nothing and is called that on the page. Only a reading by the agent makes a match.
- **The match is a drawing**: points asked on one side, work on the other, a wire for each piece of evidence, and a gap where there is none. Choosing a point shows their words beside the CV's.
- **One figure of 100**: covered counts one, partly a half, a gap nothing, and a required point counts double. It is a function of the recorded reading, so the same reading always gives the same figure and the person can check it.
- **One line of steps**: find, match, tailor, send, applied, drawn on top of every sheet with the same names and numbers. The home is a wall with a column under each step, and choosing an offer anywhere takes the person to it at its step. The cover, the list of offers and the list of applications are gone.
- **Two stores, one view.** An offer nobody wrote a CV for stays on the shelf, one with a CV is a desk on the board, and `pipeline.py` puts both in line. An offer the person brings goes on the shelf too, so it gets its match before a CV like any other.
- **A month by default.** Companies list offers for a year and more: of 1,259 that fitted, 190 were of the last month and half were older than 110 days.
- **Where an offer comes from** is worked out from its board, its link or the person's words. It is not stored, so a site named later is named for old offers too.
- **`Shelf` guards the offers found** as `Board` guards the ones worked on. Taking an offer carries its reading to the desk.

## Considered Options

- *No figure, only counts in words*: the first choice, because a figure looks more exact than a reading is. The owner asked for one; the page says what it measures and that it is not a chance of getting the job.
- *A figure given by the agent*: it would change from one reading to the next with nothing to check it against. Rejected.
- *One table for finds and desks*: one kind of offer from start to end, at the price of moving data people already have and of a desk without a CV. Rejected: the two change for different reasons, and one view joins them.
- *A board with cards to drag*: the step of an offer follows from what was done with it, so there is nothing to drag. Rejected.
- *LinkedIn first*: more offers, but it refuses programs. Left for later, at a low rate and from guest pages only.

## Consequences

A few points between two offers mean nothing, since readings differ slightly. A company without one of the three boards is not found; its offers can still be pasted in. Data of an earlier format is refused, not converted: the owner wants no code for older versions.
