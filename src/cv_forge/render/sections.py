"""The sections of the CV, in the one order every format prints them.

The order is that of a technical CV in AI and software engineering: who this
is, then the evidence (roles held, research published, inventions filed), then
what they can do, then how they were formed, then how they work with people and
with the community, and the personal last. The web page, the PDF and its LaTeX
source, the Typst source and the Markdown all read it from here, so no format
can drift from another.

A tailored CV is the one exception, on purpose: the job decides which sections
it shows and in what order.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CvSection:
    # The section's id on the web page. Public: `#<key>` opens it.
    key: str
    # What the document formats, the MCP section tools and a tailoring spec
    # call it. Public too: a spec names its sections by this.
    name: str


SECTIONS: tuple[CvSection, ...] = (
    CvSection("profile", "Profile and Goals"),
    CvSection("experience", "Professional Experience"),
    CvSection("research", "Academic Research Experience"),
    CvSection("patents", "Patents"),
    CvSection("skills", "Skills"),
    CvSection("education", "Education"),
    CvSection("courses", "Courses and Certifications"),
    CvSection("leadership", "Leadership & Communication"),
    CvSection("activities", "Other Activities Related to CS"),
    CvSection("languages", "Languages"),
    CvSection("interests", "Hobbies and Interests"),
)

SECTION_KEYS: tuple[str, ...] = tuple(section.key for section in SECTIONS)
SECTION_NAMES: tuple[str, ...] = tuple(section.name for section in SECTIONS)
