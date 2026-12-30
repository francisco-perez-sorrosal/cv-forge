"""A small resume and the two-page CV picked from it."""

from __future__ import annotations

from cv_forge.models.two_page import TwoPageSpec

RESUME = {
    "personal_info": {
        "name": "Ana Test",
        "label": "Engineer",
        "email": "ana@example.com",
        "url": "https://example.com/",
        "profiles": [
            {"network": "LinkedIn", "url": "https://linkedin.com/in/ana"},
            {"network": "GitHub", "url": "https://github.com/ana"},
        ],
    },
    "institutions": [
        {"id": "inst-acme", "name": "Acme Inc.", "type": "company"},
        {"id": "inst-uni", "name": "Uni", "type": "university"},
    ],
    "work": [
        {
            "id": "work-own",
            "institution_id": "inst-acme",
            "position": "Own Projects",
            "start_date": "2025",
            "projects": [
                {
                    "id": "proj-own",
                    "name": "Tool",
                    "description": "A #tool for *all*.",
                    "url": "https://github.com/ana/tool",
                    "achievements": ["Used by many."],
                }
            ],
        },
        {
            "id": "work-b",
            "institution_id": "inst-acme",
            "position": "Engineer",
            "department": "Search",
            "start_date": "2022-01",
            "end_date": "2024-05",
            "highlights": ["Advisory: Guided two teams."],
            "projects": [
                {
                    "id": "proj-b",
                    "name": "Ranker",
                    "description": "Built a ranker. It runs daily.",
                    "achievements": ["Improved recall by 5%.", "Improved speed."],
                }
            ],
        },
        {
            "id": "work-a",
            "institution_id": "inst-acme",
            "position": "Engineer",
            "department": "Ads",
            "start_date": "2020",
            "end_date": "2021",
            "projects": [{"id": "proj-a", "name": "Ads", "description": "Served ads."}],
        },
    ],
    "publications": [
        {"id": "pub-a", "name": "On Tests", "release_date": "2019", "citations": 150},
        {"id": "pub-b", "name": "On Bugs", "release_date": "2018", "citations": 99},
    ],
    "skills": [
        {
            "id": "skill-code",
            "name": "Code",
            "skills": [{"name": "Languages", "keywords": ["Python", "Go"]}],
        }
    ],
}


def spec_with(**changes) -> TwoPageSpec:
    base = {
        "summary": "An engineer.",
        "experience": [
            {"role": "work-own", "projects": ["proj-own"]},
            {
                "role": "work-b",
                "statements": [{"from": "proj-b", "begins": "Built a ranker"}],
            },
            {
                "role": "work-a",
                "statements": [{"from": "proj-a", "begins": "Served"}],
            },
        ],
    }
    return TwoPageSpec.model_validate({**base, **changes})
