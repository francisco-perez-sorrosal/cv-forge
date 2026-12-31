"""What the HTML page shows beyond the context every format shares.

Pure functions over the loaded data: no paths, no network, no clock.
"""

from __future__ import annotations

from cv_forge.data.store import ResumeStore
from cv_forge.models.resume import PersonalInfo, Profile, Resume
from cv_forge.render import html_intro, html_overview, html_panels, html_timeline
from cv_forge.render.context import Context
from cv_forge.render.html_themes import theme_context
from cv_forge.render.sentences import sentences_of

# The profile entries that carry the addresses of the typeset PDFs.
CV_PDF_NETWORK = "CV PDF"
TWO_PAGE_PDF_NETWORK = "Two-page CV PDF"
_DOCUMENTS = frozenset({CV_PDF_NETWORK, TWO_PAGE_PDF_NETWORK})


def html_page_context(
    store: ResumeStore, shared: Context, *, enrich: bool, release_tag: str | None
) -> Context:
    """Template variables that only the HTML page uses.

    *shared* is the context every format renders from: the page reads its
    split of the roles and its ordered lists instead of deriving them again.
    `release_tag` is an input, never a clock: the same tag gives the same page.
    """
    resume = store.resume
    info = resume.personal_info
    profiles = shown_profiles(info)
    role_outcomes = {w.id: html_panels.split_outcomes(w) for w in resume.work}
    depths = html_panels.disclosure_depths(resume, role_outcomes)
    scale = html_timeline.career_scale(resume, release_tag)
    return {
        "release_tag": release_tag,
        "pdf_link": info.address_of(CV_PDF_NETWORK),
        "two_page_link": info.address_of(TWO_PAGE_PDF_NETWORK),
        "shown_profiles": profiles,
        "page_description": page_description(info),
        "structured_data": structured_data(resume, profiles, release_tag),
        "role_outcomes": role_outcomes,
        "theses": html_panels.theses_by_degree(store) if enrich else {},
        # The opening: who this is, in the data's own facts and figures.
        "lede": html_intro.lede(info.summary),
        "specialties": html_intro.specialties(info.summary),
        "facts": html_intro.facts(store),
        "quote": html_intro.quote(resume.quote),
        "milestones": html_timeline.milestones(store, scale),
        "key_figures": html_intro.key_figures(resume, release_tag),
        # The overview and what sits under its tiles.
        "sections": html_overview.sections(store, shared, depths),
        "depths": depths,
        "span_styles": html_timeline.span_styles(resume, scale),
        "courses_by_date": html_panels.courses_by_date(resume),
        "publication_sources": (
            html_panels.publication_sources(store) if enrich else {}
        ),
        "publication_dates": html_panels.publication_dates(resume),
        "citation_shares": html_panels.citation_shares(resume),
        **theme_context(),
    }


# --- Head: what search engines and link previews read ---


def shown_profiles(info: PersonalInfo) -> list[Profile]:
    """The profiles the page links to by name; the PDFs have their own links."""
    return [p for p in info.profiles if p.url and p.network not in _DOCUMENTS]


def page_description(info: PersonalInfo) -> str:
    """One line about the person: name, title and the opening of their summary."""
    headline = ", ".join(part for part in (info.name, info.label) if part)
    parts = (headline, *sentences_of(info.summary)[:1])
    return ". ".join(part for part in parts if part)


def structured_data(
    resume: Resume, profiles: list[Profile], release_tag: str | None
) -> Context:
    """The page as schema.org JSON-LD: a ProfilePage about the person.

    It repeats only what the page itself shows, with `profiles` the links the
    page displays. Email, phone and postal address stay out.
    """
    info = resume.personal_info
    schools = (resume.institution_by_id(e.institution_id) for e in resume.education)
    keywords = (k for group in resume.skills for s in group.skills for k in s.keywords)
    person = {
        "@type": "Person",
        "name": info.name,
        "jobTitle": info.label,
        "description": page_description(info),
        "sameAs": [p.url for p in profiles],
        "alumniOf": [
            {"@type": "EducationalOrganization", "name": name}
            for name in dict.fromkeys(school.name for school in schools if school)
        ],
        "knowsAbout": list(dict.fromkeys(keywords)),
        "knowsLanguage": [language.language for language in resume.languages],
    }
    modified = release_date(release_tag)
    return {
        "@context": "https://schema.org",
        "@type": "ProfilePage",
        **({"dateModified": modified} if modified else {}),
        "mainEntity": {name: value for name, value in person.items() if value},
    }


def release_date(release_tag: str | None) -> str | None:
    """ISO date of a calendar-versioned release tag; None for any other tag."""
    released = html_timeline.release_day(release_tag)
    return released.isoformat() if released else None
