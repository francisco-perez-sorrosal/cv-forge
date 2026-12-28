"""What is read off the Google Scholar and Google Patents pages."""

from __future__ import annotations

import httpx2
import pytest

from cv_forge.data import public_record
from cv_forge.data.public_record import (
    Grant,
    PageRefusedError,
    PublicRecordError,
    fetch_page,
    parse_scholar_profile,
    read_patent,
    scholar_profile_url,
)
from cv_forge.models.resume import Profile
from tests.support.public_pages import application_page, grant_page, scholar_page

APPLICATION_URL = "https://patents.google.com/patent/US20240000001A1/en"
GRANT_URL = "https://patents.google.com/patent/US12345678B2/en"


@pytest.fixture
def serve(monkeypatch):
    """Answer `fetch_page` from a dict of pages by address."""

    def _serve(pages: dict[str, bytes]) -> None:
        monkeypatch.setattr(public_record, "fetch_page", pages.__getitem__)

    return _serve


class TestScholarProfile:
    def test_reads_title_count_and_year_of_each_work(self):
        page = scholar_page(
            (
                "Widgets & {Highly-Available} gears",
                "Conf. on Widgets, 1-9",
                211,
                "2006",
            ),
            ("Uncited", "", "", ""),
        )

        first, second = parse_scholar_profile(page)

        assert first.title == "Widgets & {Highly-Available} gears"
        assert (first.citations, first.year, first.patent_number) == (211, "2006", None)
        assert (second.citations, second.year) == (0, "")

    @pytest.mark.parametrize(
        ("source", "number"),
        [
            ("US Patent App. 18/365,941", "18/365,941"),
            ("US Patent 12,561,867", "12,561,867"),
            ("Patently Good Journal 12", None),
        ],
    )
    def test_tells_patents_from_papers(self, source, number):
        (work,) = parse_scholar_profile(scholar_page(("A work", source, 2, "2024")))
        assert work.patent_number == number

    def test_reads_the_page_in_the_charset_it_declares(self):
        page = scholar_page(("Señales", "X", 1, "2009"), charset="ISO-8859-1")
        assert parse_scholar_profile(page)[0].title == "Señales"

    @pytest.mark.parametrize(
        "page",
        [
            b"<html><body>Please show you are not a robot</body></html>",
            scholar_page(("A work", "X", "many", "2009")),
            scholar_page(("A work", "X", 5, "2009")).replace(b"gsc_a_ac", b"renamed"),
        ],
        ids=["no profile", "count is not a number", "count is gone"],
    )
    def test_a_page_it_does_not_understand_is_an_error_not_a_zero(self, page):
        with pytest.raises(PublicRecordError):
            parse_scholar_profile(page)

    def test_address_comes_from_the_profile_link_of_the_resume(self, minimal_resume):
        link = Profile(
            network="Google Scholar",
            username="x",
            url="https://scholar.google.com/citations?hl=es&user=abcAAAAJ",
        )
        info = minimal_resume.personal_info.model_copy(update={"profiles": [link]})
        resume = minimal_resume.model_copy(update={"personal_info": info})

        assert scholar_profile_url(resume) == (
            "https://scholar.google.com/citations?user=abcAAAAJ&hl=en&pagesize=100"
        )


class TestPatent:
    def test_pending_application_has_no_grant(self, serve):
        serve({APPLICATION_URL: application_page("18/000,001")})
        record = read_patent(APPLICATION_URL)
        assert record.application_number == "18/000,001"
        assert record.grant is None

    @pytest.mark.parametrize("address", [APPLICATION_URL, GRANT_URL])
    def test_grant_is_read_from_its_own_page(self, serve, address):
        serve(
            {
                APPLICATION_URL: application_page(
                    "18/000,001", granted_as="US12345678B2"
                ),
                GRANT_URL: grant_page("18/000,001", "12345678", "2026-09-01"),
            }
        )
        assert read_patent(address).grant == Grant("12,345,678", "2026", GRANT_URL)

    def test_grant_of_another_application_is_refused(self, serve):
        serve(
            {
                APPLICATION_URL: application_page(
                    "18/000,001", granted_as="US12345678B2"
                ),
                GRANT_URL: grant_page("19/999,999", "12345678", "2026-09-01"),
            }
        )
        with pytest.raises(PublicRecordError):
            read_patent(APPLICATION_URL)


class TestFetch:
    @pytest.mark.parametrize(
        ("status", "error"),
        [(429, PageRefusedError), (403, PageRefusedError), (500, PublicRecordError)],
    )
    def test_anything_but_the_page_is_an_error(self, monkeypatch, status, error):
        monkeypatch.setattr(
            httpx2, "get", lambda url, **_: httpx2.Response(status, content=b"no")
        )
        with pytest.raises(error, match=str(status)):
            fetch_page("https://example.com/")

    def test_a_failed_connection_is_an_error(self, monkeypatch):
        def refuse(url, **_):
            raise httpx2.ConnectError("no route")

        monkeypatch.setattr(httpx2, "get", refuse)
        with pytest.raises(PublicRecordError, match="no route"):
            fetch_page("https://example.com/")
