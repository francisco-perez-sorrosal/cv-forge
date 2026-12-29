"""The two-page CV: picks resolved from the resume, and the PDF they make."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from cv_forge.cli.main import main
from cv_forge.cli.two_page_pdf import DoesNotFitError, compile_two_page_pdf
from cv_forge.models.resume import Resume
from cv_forge.models.two_page import TwoPageSpec
from cv_forge.render.two_page.content import TwoPageSpecError, two_page_content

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


def content_of(spec: TwoPageSpec) -> dict:
    return two_page_content(Resume.model_validate(RESUME), spec, "Ask me")


def picking(**statement) -> TwoPageSpec:
    return spec_with(experience=[{"role": "work-b", "statements": [statement]}])


def words(runs: list[dict]) -> str:
    return "".join(run["text"] for run in runs)


def problems_of(spec: TwoPageSpec) -> list[str]:
    with pytest.raises(TwoPageSpecError) as raised:
        content_of(spec)
    return raised.value.problems


class TestStatements:
    @pytest.mark.parametrize(
        ("pick", "printed"),
        [
            pytest.param(
                {"from": "proj-b", "begins": "Built"},
                "Built a ranker.",
                id="one sentence of the prose",
            ),
            pytest.param(
                {"from": "proj-b", "begins": "Improved recall"},
                "Improved recall by 5%.",
                id="achievement",
            ),
            pytest.param(
                {"from": "proj-b", "begins": "Improved recall", "named": True},
                "Ranker: Improved recall by 5%.",
                id="achievement with its project's name",
            ),
            pytest.param(
                {"from": "work-b", "begins": "Guided"},
                "Guided two teams.",
                id="highlight without its label",
            ),
        ],
    )
    def test_statement_prints_the_words_of_the_data(self, pick, printed):
        (job,) = content_of(picking(**pick))["experience"]
        assert words(job["teams"][0]["statements"][0]) == printed

    def test_opening_that_matches_nothing_is_reported(self):
        assert problems_of(picking(**{"from": "proj-b", "begins": "Invented"})) == [
            'proj-b: no statement begins "Invented"'
        ]

    def test_opening_that_matches_two_statements_is_reported(self):
        assert problems_of(picking(**{"from": "proj-b", "begins": "Improved"})) == [
            'proj-b: several statements begin "Improved"'
        ]


class TestPicksThatNameNothing:
    def test_every_unknown_name_is_reported_at_once(self):
        spec = spec_with(
            patents=["patent-x"],
            publications=["pub-x"],
            education=["edu-x"],
            skills=[{"label": "Code", "keywords": ["Python", "Cobol"]}],
        )
        assert problems_of(spec) == [
            'no patent has the id "patent-x"',
            'no publication has the id "pub-x"',
            'no degree has the id "edu-x"',
            'skill "Cobol" (Code) is not in the resume',
        ]

    def test_emphasis_that_marks_nothing_is_reported(self):
        spec = spec_with(emphasis={"bold": ["ranker", "rocket"]})
        assert problems_of(spec) == ['emphasis "rocket" is not in the text']

    @pytest.mark.parametrize(
        "role",
        [
            {"role": "work-b"},
            {
                "role": "work-b",
                "projects": ["proj-b"],
                "statements": [{"from": "proj-b", "begins": "Built"}],
            },
            {"role": "work-b", "project": ["proj-b"]},
        ],
        ids=["nothing", "both kinds", "misspelt field"],
    )
    def test_role_takes_one_kind_of_content(self, role):
        with pytest.raises(ValidationError):
            spec_with(experience=[role])


class TestContent:
    def test_teams_share_a_heading_while_title_and_employer_stay(self):
        jobs = content_of(spec_with())["experience"]
        assert [(j["position"], j["period"], len(j["teams"])) for j in jobs] == [
            ("Own Projects", "2025–Now", 1),
            ("Engineer", "2020–2024", 2),
        ]

    def test_phrases_and_percentages_are_set_apart(self):
        spec = picking(**{"from": "proj-b", "begins": "Improved recall"})
        marked = spec.model_copy(
            update={"emphasis": spec.emphasis.model_copy(update={"italic": ["recall"]})}
        )
        (job,) = content_of(marked)["experience"]
        assert [
            (r["text"], r["style"])
            for r in job["teams"][0]["statements"][0]
            if r["style"] != "plain"
        ] == [("recall", "italic"), ("5%", "bold")]

    def test_only_papers_cited_a_hundred_times_stand_out(self):
        papers = content_of(spec_with(publications=["pub-a", "pub-b"]))["publications"]
        assert [p["well_cited"] for p in papers] == [True, False]

    def test_email_address_stays_out(self):
        assert "ana@example.com" not in str(content_of(spec_with()))


class TestPdf:
    @pytest.fixture(scope="class")
    def pdf_text(self, tmp_path_factory) -> str:
        directory = tmp_path_factory.mktemp("two-page")
        pdf = compile_two_page_pdf(content_of(spec_with()), directory / "cv.pdf")
        assert pdf.read_bytes().startswith(b"%PDF")
        assert [p.name for p in directory.iterdir()] == ["cv.pdf"]
        return pdf.read_bytes().decode("latin-1")

    def test_links_reach_the_profiles_and_the_project(self, pdf_text):
        for url in ("linkedin.com/in/ana", "github.com/ana/tool", "example.com/"):
            assert url in pdf_text

    def test_text_that_cannot_fit_is_refused(self, tmp_path):
        content = content_of(spec_with(summary="A long story. " * 2000))
        with pytest.raises(DoesNotFitError):
            compile_two_page_pdf(content, tmp_path / "cv.pdf")
        assert list(tmp_path.iterdir()) == []


class TestCommandLine:
    @pytest.fixture
    def data_dir(self, tmp_path) -> Path:
        directory = tmp_path / "data"
        directory.mkdir()
        (directory / "resume.yaml").write_text(yaml.safe_dump(RESUME))
        return directory

    def write_spec(self, data_dir: Path, spec: TwoPageSpec) -> None:
        text = yaml.safe_dump(spec.model_dump(by_alias=True))
        (data_dir / "two-page.yaml").write_text(text)

    def test_render_writes_the_release_asset(self, data_dir, tmp_path):
        self.write_spec(data_dir, spec_with())
        out = tmp_path / "out"
        arguments = ["render", "-f", "two-page", "--data-dir", str(data_dir)]
        assert main([*arguments, "-o", str(out)]) == 0
        assert [p.name for p in out.iterdir()] == [
            "FranciscoPerezSorrosal_CV_2pages.pdf"
        ]

    def test_render_without_a_spec_says_which_file_is_missing(
        self, data_dir, tmp_path, capsys
    ):
        arguments = ["render", "-f", "two-page", "--data-dir", str(data_dir)]
        assert main([*arguments, "-o", str(tmp_path / "out")]) == 2
        assert "two-page.yaml" in capsys.readouterr().err

    def test_validate_reports_a_pick_the_data_no_longer_holds(self, data_dir, capsys):
        self.write_spec(data_dir, spec_with(patents=["patent-gone"]))
        assert main(["validate", "--data-dir", str(data_dir)]) == 3
        assert "patent-gone" in capsys.readouterr().err

    def test_validate_passes_a_spec_that_resolves(self, data_dir):
        self.write_spec(data_dir, spec_with())
        assert main(["validate", "--data-dir", str(data_dir)]) == 0


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="needs pdftotext")
def test_layout_reads_marks_in_the_data_as_text(tmp_path):
    pdf = compile_two_page_pdf(content_of(spec_with()), tmp_path / "cv.pdf")
    typed = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True)
    assert "A #tool for *all*." in typed.stdout
