---
id: dec-010
draft_id: dec-draft-7c41e9b2
title: List the hosted server in the MCP registry again, published by the deploy workflow
status: accepted
category: architectural
date: 2026-12-28
summary: The official MCP registry lists the deployed server by its address, with no bundle and no copy of the CV. `deploy-mcp.yml` publishes `server.json` after a verified deploy, logging in with GitHub's identity token, and marks earlier versions deprecated.
tags: [distribution, mcp-registry, release, ci]
made_by: fperezsorrosal
agent_type: orchestrator
branch: fix/typst-icons-and-registry
pipeline_tier: lightweight
affected_files:
  - server.json
  - .github/workflows/deploy-mcp.yml
  - scripts/release.sh
  - tests/mcp/test_registry_listing.py
---

## Context

dec-003 deleted `server.json` together with the MCPB bundles and left listing the server again as a task for when its address had settled. Deleting the file did not delete the listing: the registry kept serving versions 0.0.1 and 0.0.3, whose bundles hold a CV from 2025. The owner asked on 2026-12-28 that the registry always point to the latest PDF.

## Decision

List the hosted server through `remotes`, with no `packages`. The server follows the latest CV release, so the listing stays right without being republished. The address of the latest PDF is in the publisher metadata too, for readers that do not connect.

A job in `deploy-mcp.yml` publishes the listing after the live check passes. `release.sh` writes the version, as it does for the plugin manifests. Every earlier active version is marked deprecated, not deleted: a deprecated version can still be inspected and says what to use.

This amends the part of dec-003 about the registry entry. The removal of the MCPB bundles stands.

## Considered Options

### Publish by hand

No workflow change, but a manual step is forgotten, which is how the listing went stale.

### Delete the old versions and list nothing

Nothing stale is left, but the CV can no longer be found there, and the owner asked for a listing.

### Publish from the deploy workflow (chosen)

One file and one job, with no stored credential. A registry outage fails that job only: the server is already live.

## Consequences

- Each release adds a version to the registry and deprecates the one before.
- The pinned `mcp-publisher` has to be raised by hand when the registry stops accepting it.
