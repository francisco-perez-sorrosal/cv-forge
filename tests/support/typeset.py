"""Resume data and checks shared by the LaTeX and Typst render tests."""

from __future__ import annotations

from cv_forge.models.resume import (
    BookReview,
    Certificate,
    Conference,
    EntryId,
    Interest,
    LeadershipCategory,
    LeadershipItem,
    Membership,
    Profile,
    Project,
    Publication,
    Resume,
    WorkEntry,
)
from cv_forge.models.semantics import (
    Relationship,
    RelationshipType,
    SemanticOverlay,
)
from cv_forge.models.tailoring import SectionDirective, TailoringSpec

EVERY_SECTION = (
    "Profile and Goals",
    "Professional Experience",
    "Patents",
    "Academic Research Experience",
    "Skills",
    "Courses and Certifications",
    "Education",
    "Leadership & Communication",
    "Languages",
    "Other Activities Related to CS",
    "Hobbies and Interests",
)


def fully_populated(resume: Resume) -> Resume:
    """*resume* plus the sections, contact details and entry fields it lacks."""
    personal_info = resume.personal_info.model_copy(
        update={
            # The characters the escape filter handles, in running text.
            "summary": "Builds C# tools <fast> @ $0 cost.",
            "url": "https://example.com/",
            "profiles": [
                Profile(network="GitHub", username="octo"),
                Profile(network="LinkedIn", username="octo-in"),
            ],
        }
    )
    highlights_only = WorkEntry(
        id=EntryId("work-acme-2016"),
        institution_id=EntryId("inst-acme"),
        position="Engineer",
        location="Remote",
        start_date="2016",
        end_date="2017",
        highlights=["Shipped v1."],
    )
    goal_driven = WorkEntry(
        id=EntryId("work-acme-2012"),
        institution_id=EntryId("inst-acme"),
        position="Developer",
        start_date="2012",
        end_date="2015",
        projects=[
            Project(
                id=EntryId("proj-search"),
                name="Search",
                goal="Find widgets.",
                description="Index them.",
                description_label="Approach",
                achievements=["Faster.", "Smaller."],
            ),
        ],
    )
    education = [
        entry.model_copy(update={"location": "Boston"}) for entry in resume.education
    ]
    return resume.model_copy(
        update={
            "personal_info": personal_info,
            "work": [*resume.work, highlights_only, goal_driven],
            "education": education,
            "conferences": [
                *resume.conferences,
                Conference(
                    id=EntryId("conf-summit-2021"),
                    name="Widget Summit",
                    start_date="2021-05-01",
                    location="Lisbon",
                    role="speaker",
                ),
            ],
            "memberships": [
                *resume.memberships,
                Membership(
                    id=EntryId("member-ieee"),
                    organization="IEEE",
                    url="https://ieee.org",
                ),
            ],
            "quote": "Make it work, then make it right.",
            "certificates": [
                Certificate(
                    id=EntryId("cert-ml"),
                    name="Applied ML",
                    date="2020",
                    institution_id=EntryId("inst-testuni"),
                    format="Online",
                    url="https://example.com/cert",
                ),
            ],
            "leadership": [
                LeadershipCategory(
                    name="Mentoring",
                    items=[LeadershipItem(label="Team", description="Mentors five.")],
                ),
            ],
            "projects": [
                Project(
                    id=EntryId("proj-oss"),
                    name="Open Widget",
                    description="A library.",
                    url="https://example.com/oss",
                ),
            ],
            "book_reviews": [
                BookReview(
                    id=EntryId("review-widgets"),
                    title="Widgets in Action",
                    author="B. Author",
                    publisher="Press",
                    date="2019",
                ),
            ],
            "interests": [Interest(name="Climbing", description="Climbs.")],
        }
    )


def with_presentation(semantics: SemanticOverlay) -> SemanticOverlay:
    presented = Relationship(
        source_id=EntryId("proj-widget"),
        target_id=EntryId("conf-summit-2021"),
        type=RelationshipType.presented_at,
    )
    return semantics.model_copy(
        update={"relationships": [*semantics.relationships, presented]}
    )


def with_publications_of_any_year(resume: Resume) -> Resume:
    """*resume* plus papers no academic job covers, one of them undated."""
    return resume.model_copy(
        update={
            "publications": [
                *resume.publications,
                Publication(
                    id=EntryId("pub-industry-2022"),
                    name="Widgets at Scale",
                    publisher="KDD 2022",
                    release_date="2022",
                ),
                Publication(
                    id=EntryId("pub-undated"),
                    name="Widgets Without a Date",
                    publisher="Widget Workshop",
                ),
            ]
        }
    )


def every_section_spec() -> TailoringSpec:
    return TailoringSpec(
        job_title="Test Role",
        section_order=[
            SectionDirective(section_name=name, include=True, position=position)
            for position, name in enumerate(EVERY_SECTION)
        ],
    )
