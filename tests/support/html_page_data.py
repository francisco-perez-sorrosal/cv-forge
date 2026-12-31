"""Resume data for the HTML page tests, and the pages rendered from it.

The showcase resume fills in the outcomes, goals, teams and thesis that the
minimal fixtures lack. The every-section resume adds whatever else the page
can show, so that one text can be put through every field the page prints.
"""

from __future__ import annotations

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import (
    EntryId,
    Location,
    Profile,
    Project,
    Publication,
    Resume,
    WorkEntry,
)
from cv_forge.models.semantics import Relationship, RelationshipType, SemanticOverlay
from cv_forge.render.renderers import render_html
from tests.support import minimal_data
from tests.support.html_page import Page, parse_page
from tests.support.typeset import fully_populated, with_text_in_every_field

# --- The showcase resume ---

THESIS = "PhD Thesis: Parsing Widgets at Scale"


def with_outcomes(resume: Resume) -> Resume:
    """*resume* plus the outcomes, goals, teams, thesis and contact details it lacks."""
    personal_info = resume.personal_info.model_copy(
        update={
            "summary": "I build widgets. I also parse them.",
            "phone": "+1 555 0100",
            "url": "https://example.com/",
            "location": Location(city="Boston", region="MA", postal_code="02139"),
            "profiles": [
                *resume.personal_info.profiles,
                Profile(network="CV PDF", url="https://example.com/cv.pdf"),
            ],
        }
    )
    ranking = WorkEntry(
        id=EntryId("work-acme-2023"),
        institution_id=EntryId("inst-acme"),
        department="Search Quality",
        position="Senior Engineer",
        start_date="2022-06",
        end_date="2022-12",
        summary="Tech lead for ranking.",
        roles=["Tech Lead", "ML Engineer"],
        highlights=["Led a team of 5.", "Built the ML pipeline."],
        projects=[
            Project(
                id=EntryId("proj-widget"),
                name="Widget Builder",
                goal="Cut the build time of widgets.",
                description="Compiles widgets ahead of time.",
                description_label="Approach",
                highlights=["Launched v1.0."],
                achievements=[
                    "Cut build time by 40%.",
                    "Adopted by 12 teams.",
                    "Won the tooling award.",
                ],
                keywords=["python", "ml"],
            ),
            Project(
                id=EntryId("proj-ranker"),
                name="Ranker",
                goal="Rank widgets by relevance.",
                achievements=[
                    # An ampersand shows whether text is escaped exactly once.
                    "Raised precision & recall by 5%.",
                    "Retired two legacy models.",
                ],
                keywords=["ranking"],
            ),
        ],
    )
    build_farm = WorkEntry(
        id=EntryId("work-acme-2019"),
        institution_id=EntryId("inst-acme"),
        department="Platform",
        position="Engineer",
        start_date="2019",
        end_date="2019",
        summary="Kept the build farm running.",
        projects=[
            Project(
                id=EntryId("proj-farm"),
                name="Build Farm",
                description="Runs every build.",
            ),
        ],
    )
    doctorate = WorkEntry(
        id=EntryId("work-testuni-2020"),
        institution_id=EntryId("inst-testuni"),
        department="School of CS",
        position="Researcher",
        start_date="2018",
        end_date="2020",
        roles=["Researcher"],
        summary="NLP research.",
        projects=[
            Project(
                id=EntryId("proj-thesis"),
                name=THESIS,
                goal="Show that widgets parse in linear time.",
                description="Advisor: Prof. Example.",
            ),
        ],
    )
    return resume.model_copy(
        update={
            "personal_info": personal_info,
            "work": [ranking, build_farm, doctorate],
        }
    )


def with_thesis_supervision(semantics: SemanticOverlay) -> SemanticOverlay:
    supervision = Relationship(
        source_id=EntryId("proj-thesis"),
        target_id=EntryId("edu-testuni-phd"),
        type=RelationshipType.supervised_by,
        description="Thesis written for the doctorate",
    )
    return semantics.model_copy(
        update={"relationships": [*semantics.relationships, supervision]}
    )


def work_projects(store: ResumeStore) -> list[Project]:
    return [project for work in store.resume.work for project in work.projects]


# --- The long showcase ---

# Long enough to crowd the trail at any width, three levels deep.
LONG_ROLE = "work-acme-2024"
LONG_PROJECT = "proj-reconciliation"

_EARLIER_DEPARTMENTS = ("Catalog Quality", "Query Understanding", "Data Platform")


def with_a_long_career(resume: Resume) -> Resume:
    """*resume* plus enough roles, projects and papers to scroll through.

    What a reader does to a page (keeping their place, following the trail)
    only shows on one that is several windows long, and a short title never
    crowds anything.
    """
    latest = WorkEntry(
        id=EntryId(LONG_ROLE),
        institution_id=EntryId("inst-acme"),
        department="Search Quality and Ranking Infrastructure",
        position="Principal Machine Learning Engineer",
        start_date="2024",
        summary="Technical lead for reconciliation.",
        roles=["Tech Lead", "Architect"],
        highlights=["Led three teams across two sites.", "Set the technical plan."],
        projects=[
            _numbered_project(
                LONG_PROJECT,
                "Cross-Lingual Widget Reconciliation and Training Pipeline",
            ),
            _numbered_project("proj-ingestion", "Streaming Widget Ingestion"),
            _numbered_project("proj-evaluation", "Offline Evaluation Harness"),
        ],
    )
    earlier = [
        WorkEntry(
            id=EntryId(f"work-acme-{year}"),
            institution_id=EntryId("inst-acme"),
            department=department,
            position="Senior Engineer",
            start_date=str(year),
            end_date=str(year + 1),
            highlights=["Ran the on-call rotation.", "Cut the backlog in half."],
            projects=[
                _numbered_project(f"proj-{year}-{part}", f"{department} {part.title()}")
                for part in ("index", "serving", "tooling")
            ],
        )
        for year, department in zip(
            (2010, 2008, 2006), _EARLIER_DEPARTMENTS, strict=True
        )
    ]
    papers = [
        Publication(
            id=EntryId(f"pub-widgets-{number}"),
            name=f"Scaling Widget Reconciliation, Part {number}",
            publisher="Widget Workshop",
            release_date=str(2010 + number),
            authors=["A. Test", "B. Author"],
            citations=10 * number,
        )
        for number in range(1, 7)
    ]
    return resume.model_copy(
        update={
            "work": [latest, *resume.work, *earlier],
            "publications": [*resume.publications, *papers],
        }
    )


def _numbered_project(project_id: str, name: str) -> Project:
    return Project(
        id=EntryId(project_id),
        name=name,
        start_date="2024",
        goal="Match every widget with the record that describes it.",
        description="Scores candidate pairs, then resolves what the scores disagree on.",
        description_label="Approach",
        achievements=[
            "Raised match precision by 12%.",
            "Halved the training time.",
            "Served 3 million widgets a day.",
        ],
        highlights=["Rolled out in two stages."],
        keywords=["python", "ranking", "embeddings"],
    )


def long_showcase_store() -> ResumeStore:
    """Every section, over a career long enough to scroll: the browser's page."""
    return ResumeStore(
        with_a_long_career(with_every_section(minimal_data.resume())),
        with_thesis_supervision(minimal_data.semantics()),
    )


# --- One text in every field ---

# Markup, quotes, ampersands, entities, template syntax and the tags that end
# a script, a style or a title. Single spaces, so a value survives collapsed
# whitespace, and no sentence end, so the page description quotes the summary
# whole.
HOSTILE_MARKUP = (
    """<b>bold</b> <img src=x onerror=alert(1)> "double" 'single' `tick` R&D """
    """&amp; &#60; &lt </script><script>alert(1)</script> </style> </title> """
    """<!-- --> ]]> {{ name }} C:\\dir"""
)


def with_every_section(resume: Resume) -> Resume:
    """The showcase resume plus the sections and keywords it leaves empty."""
    populated = fully_populated(with_outcomes(resume))
    interests = [
        interest.model_copy(update={"keywords": ["bouldering"]})
        for interest in populated.interests
    ]
    return populated.model_copy(update={"interests": interests})


def page_holding(
    text: str, resume: Resume, semantics: SemanticOverlay, *, enrich: bool
) -> tuple[Page, dict[str, str]]:
    """The page of a resume whose free-text fields all hold a numbered *text*.

    Returns the page and the value each field received.
    """
    filled, _, values = with_text_in_every_field(with_every_section(resume), text)
    store = ResumeStore(filled, with_thesis_supervision(semantics))
    return parse_page(render_html(store, enrich=enrich)), values
