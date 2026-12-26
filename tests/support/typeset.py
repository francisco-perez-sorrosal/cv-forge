"""Resume data and checks shared by the LaTeX, Typst and HTML render tests."""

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

# Every character LaTeX or Typst reads as syntax, alone and in the pairs that
# mean something together. Quotes are in as well: the engines typeset them and
# the tests read them back as typed. `--`, `---` and `...` are left out, which
# an engine merges into one dash or ellipsis on purpose.
HOSTILE_TEXT = (
    r"\ { } $ & # % _ ~ ^ ` < > | * [ ] @ = + - / ! ? ( ) ; : , . "
    r""""q" 'q' \n {x} $y$ #z %c a&b _e_ *s* `r` [b] <l> @r ~t ^u """
    r"// /* */ -? #set"
)

# Fields the renderers interpret instead of printing: references, closed
# vocabularies that select a branch, and dates the period filters parse.
INTERPRETED_FIELDS = frozenset(
    {
        "id",
        "institution_id",
        "type",
        "status",
        "network",
        "role",
        "start_date",
        "end_date",
    }
)

# Each filled field starts with a number of its own, so a damaged value can be
# traced to its field. Digits only: LaTeX never hyphenates them.
FIRST_FIELD_NUMBER = 70001

PROFILE_OVERRIDE_FIELD = "tailoring.profile_override"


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
                Profile(network="CV PDF", url="https://example.com/cv.pdf"),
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


def every_section_spec(profile_override: str = "") -> TailoringSpec:
    return TailoringSpec(
        job_title="Test Role",
        section_order=[
            SectionDirective(section_name=name, include=True, position=position)
            for position, name in enumerate(EVERY_SECTION)
        ],
        profile_override=profile_override,
    )


def with_text_in_every_field(
    resume: Resume, text: str
) -> tuple[Resume, TailoringSpec, dict[str, str]]:
    """Put a numbered copy of *text* in every free-text field.

    Returns the filled resume, a spec for every section whose profile override
    is filled too, and the value each field received, keyed by the field's
    path. An empty *text* leaves only the numbers: a render of that resume
    shows which fields reach the page at all.
    """
    values: dict[str, str] = {}

    def fill(node: object, path: str) -> object:
        if isinstance(node, dict):
            return {
                key: value
                if key in INTERPRETED_FIELDS
                else fill(value, f"{path}.{key}" if path else key)
                for key, value in node.items()
            }
        if isinstance(node, list):
            return [fill(item, f"{path}[{index}]") for index, item in enumerate(node)]
        if isinstance(node, str):
            values[path] = _numbered(len(values), text)
            return values[path]
        return node

    filled = Resume.model_validate(fill(resume.model_dump(), ""))
    values[PROFILE_OVERRIDE_FIELD] = _numbered(len(values), text)
    return filled, every_section_spec(values[PROFILE_OVERRIDE_FIELD]), values


def fields_on_the_page(printed: str, values: dict[str, str]) -> list[str]:
    """Fields whose number shows in the *printed* text of a render."""
    printed = unspaced(printed)
    return [field for field, value in values.items() if _number_of(value) in printed]


def fields_not_printed_as_written(
    printed: str, printed_plain: str, values: dict[str, str]
) -> list[str]:
    """Fields that reach the page with plain text but not with their value whole.

    *printed* is the text of the render under test and *printed_plain* that of
    the same resume holding only the field numbers. Line breaks fall wherever
    the layout puts them, so the comparison ignores all whitespace.
    """
    printed = unspaced(printed)
    return [
        field
        for field in fields_on_the_page(printed_plain, values)
        if unspaced(values[field]) not in printed
    ]


def lines_left_as_typed(source: str, text: str) -> list[str]:
    """Lines of the rendered *source* that hold *text* without any escaping."""
    return [line for line in source.splitlines() if text in line]


def unspaced(text: str) -> str:
    return "".join(text.split())


def _numbered(index: int, text: str) -> str:
    return f"{FIRST_FIELD_NUMBER + index} {text}".strip()


def _number_of(value: str) -> str:
    return value.split(maxsplit=1)[0]
