---
id: dec-011
draft_id: dec-draft-4b8e17c6
title: Update citations from Google Scholar and patent statuses from Google Patents, on the maintainer's machine, before a release
status: accepted
category: architectural
date: 2026-12-28
summary: `cv-forge update-data` edits citation counts and patent statuses in the `cv` data files from two public pages. It runs before the release tag, not in the publish workflow, and never works around a site that refuses it.
tags: [data-layer, cli, citations, patents, release]
made_by: fperezsorrosal
agent_type: orchestrator
branch: feat/update-data
pipeline_tier: lightweight
affected_files:
  - src/cv_forge/data/public_record.py
  - src/cv_forge/data/update.py
  - src/cv_forge/data/snapshot.py
  - src/cv_forge/cli/main.py
  - plugins/cv-forge/skills/cv-publish/SKILL.md
---

## Context

The owner asked for the latest citation counts and patent statuses, from their Google Scholar page, in the data before each release. The counts in the data were old, and 14 sentences in the two files repeated them. Both patent applications had been granted, in February and September 2026, and the CV still called them applications.

On 2026-12-28 Scholar still listed the one granted in September as an application. Scholar also answered some requests from a program and refused others with HTTP 429.

## Decision

- **Counts from Scholar, statuses from Google Patents.** Each patent names its page in the `url` field the model already had. The grant is accepted only if its own page carries the same application number.
- **Exact titles.** Case and punctuation are ignored, nothing else. A near match is reported, not used. Two titles in the data were corrected to the published ones.
- **A count is stored once.** A sentence that states one writes `{citations:<publication id>}`, and `CvDataSnapshot.parse` puts the number in.
- **Doubt changes nothing.** A count that falls to zero, two cited lines with one title, or a grant the record does not show is reported and left alone.
- **Edits in the text.** Values are replaced at the position the YAML parser gives, so comments and layout stay and the diff shows only facts. The result is parsed again before it is written.
- **Before the tag.** The command runs where the maintainer reviews the diff. The release then holds the same data as the repository.
- **A refusal is final.** The client keeps its own name and does not retry. A page saved from a browser is the other way in.

## Considered Options

### Look the numbers up in the publish workflow

Nothing to remember, but data centers are refused more often, a release could fail or change by itself, and the published numbers would not be in the repository.

### A citation API (OpenAlex, Semantic Scholar, Crossref)

Open to programs, but their counts differ from Scholar's, which is the profile the CV links to.

### Rewrite the counts inside sentences

Built first. It could tie a sentence to its paper only by the old number, and when two papers reached the same count a review made it write one paper's number for another without a warning.

### Match titles approximately

Would have matched both misspelled titles, and could give one paper the count of another with a similar name.

## Consequences

- A release needs one saved page when Scholar refuses.
- The data files now hold references that only the forge fills in, so a server older than this change would show them as written: deploy the forge before publishing the data.
- New papers and patents are listed for the owner to add; the command adds none.
