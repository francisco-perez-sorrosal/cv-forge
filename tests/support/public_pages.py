"""Google Scholar and Google Patents pages, cut down to the markup that is read."""

from __future__ import annotations

from html import escape


def scholar_page(
    *works: tuple[str, str, int | str, str], charset: str = "utf-8"
) -> bytes:
    """A profile with a row for each (title, source, citations, year)."""
    rows = "".join(
        f'<tr class="gsc_a_tr"><td class="gsc_a_t">'
        f'<a href="/citations?view_op=x&amp;y" class="gsc_a_at">{escape(title)}</a>'
        f'<div class="gs_gray">A Author, B Author</div><div class="gs_gray">{escape(source)}'
        f'<span class="gs_oph">, {year}</span></div></td>'
        f'<td class="gsc_a_c"><a href="" class="gsc_a_ac gs_ibl">{citations}</a></td>'
        f'<td class="gsc_a_y"><span class="gsc_a_h gsc_a_hc gs_ibl">{year}</span></td></tr>'
        for title, source, citations, year in works
    )
    return (
        f'<html><head><meta http-equiv="Content-Type" content="text/html;charset={charset}">'
        f"</head><body><img src=x><table>{rows}</table></body></html>"
    ).encode(charset)


def application_page(application: str, *, granted_as: str | None = None) -> bytes:
    """The page of a published application, which lists its grant as an event."""
    grant = (
        f'<dd itemprop="events" itemscope repeat>'
        f'<span itemprop="title">Publication of {granted_as}</span></dd>'
        if granted_as
        else ""
    )
    return (
        f'<meta name="DC.date" content="2024-02-08">'
        f'<meta name="citation_patent_application_number" content="US:{application}">'
        f'<dd itemprop="events" itemscope repeat>'
        f'<span itemprop="title">Publication of US20240000001A1</span></dd>{grant}'
    ).encode()


def grant_page(application: str, number: str, issued: str) -> bytes:
    return (
        f'<meta name="DC.date" content="2023-08-04" scheme="dateSubmitted">'
        f'<meta name="citation_patent_application_number" content="US:{application}">'
        f'<meta name="citation_patent_number" content="US:{number}">'
        f'<meta name="DC.date" content="{issued}" scheme="issue">'
    ).encode()
