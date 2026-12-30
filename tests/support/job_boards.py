"""Answers of the three kinds of job board, in the shape each really sends."""

from __future__ import annotations

import json
from html import escape

TEXT = "You know Python and have built rankers. Cobol a plus."
PLACE = "San Francisco"


def ashby(*jobs: dict) -> bytes:
    return json.dumps({"apiVersion": "1", "jobs": list(jobs)}).encode()


def ashby_job(name: str = "one", **changes) -> dict:
    return {
        "id": name,
        "title": "Agent Engineer",
        "location": PLACE,
        "secondaryLocations": [],
        "workplaceType": "Hybrid",
        "isRemote": True,
        "isListed": True,
        "publishedAt": "2026-12-01T10:00:00.000+00:00",
        "jobUrl": f"https://jobs.ashbyhq.com/acme/{name}",
        "descriptionPlain": TEXT,
        "compensation": {"compensationTierSummary": "$200K – $300K • Equity"},
    } | changes


def greenhouse(*jobs: dict) -> bytes:
    return json.dumps({"jobs": list(jobs), "meta": {"total": len(jobs)}}).encode()


def greenhouse_job(number: int = 1, html: str = f"<p>{TEXT}</p>", **changes) -> dict:
    return {
        "id": number,
        "title": "Agent Engineer",
        "location": {"name": f"{PLACE}, CA; New York, NY"},
        "absolute_url": f"https://boards.greenhouse.io/acme/jobs/{number}",
        "first_published": "2026-12-01T10:00:00-05:00",
        # The markup comes escaped inside the JSON.
        "content": escape(html),
    } | changes


def lever(*jobs: dict) -> bytes:
    return json.dumps(list(jobs)).encode()


def lever_job(name: str = "one", **changes) -> dict:
    return {
        "id": name,
        "text": "Agent Engineer",
        "categories": {"location": PLACE, "allLocations": [PLACE, "Seattle"]},
        "workplaceType": "onsite",
        "createdAt": 1_796_119_200_000,
        "hostedUrl": f"https://jobs.lever.co/acme/{name}",
        "descriptionPlain": TEXT,
        "lists": [{"text": "You will", "content": "<li>Build</li><li>Ship</li>"}],
        "additionalPlain": "Come as you are.",
        "salaryRange": {"min": 200000, "max": 300000, "currency": "USD"},
    } | changes
