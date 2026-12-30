"""The two-page CV: picks resolved from the resume, and the PDF they make."""

from __future__ import annotations

import io
import re
import shlex
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from cv_forge.cli.main import main
from cv_forge.models.resume import Resume
from cv_forge.models.two_page import TwoPageSpec
from cv_forge.render.two_page.content import TwoPageSpecError, two_page_content
from cv_forge.render.two_page.latex import two_page_latex
from cv_forge.render.two_page.web import two_page_html
from cv_forge.typeset.two_page import (
    DoesNotFitError,
    Layout,
    Typeset,
    TypesettingError,
    compile_two_page_pdf,
    missing_program,
    typeset_two_page,
)
from tests.support.two_page_data import RESUME, spec_with

# Every character one of the two layouts would read as syntax, but the backtick:
# LaTeX prints it as a curly quote, which is what the data means by it.
EVERY_MARK = r"50% of $5 & #1 {a} \b ~c ^d _e *f* [g] <h> @i"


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

    def test_a_statement_that_opens_a_longer_one_is_named_by_all_its_words(self):
        resume = Resume.model_validate(RESUME)
        resume.work[1].projects[0].achievements = ["Cut costs", "Cut costs by half."]
        spec = picking(**{"from": "proj-b", "begins": "Cut costs"})
        (job,) = two_page_content(resume, spec, "Ask me")["experience"]
        assert words(job["teams"][0]["statements"][0]) == "Cut costs"

    def test_a_project_can_be_told_in_part(self):
        told = {"project": "proj-own", "begins": ["Used by"]}
        spec = spec_with(experience=[{"role": "work-own", "projects": [told]}])
        (job,) = content_of(spec)["experience"]
        (project,) = job["teams"][0]["projects"]
        assert (project["name"], words(project["text"])) == ("Tool", "Used by many.")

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


class TestLayouts:
    @pytest.fixture(scope="class", params=Layout)
    def made(self, request) -> tuple[Layout, Typeset]:
        missing = missing_program(request.param)
        if missing:
            pytest.skip(f"needs {missing}, which this machine lacks")
        content = content_of(spec_with(summary=EVERY_MARK))
        return request.param, typeset_two_page(content, request.param)

    def test_gives_a_pdf_and_a_picture_of_each_page(self, made):
        _, typeset = made
        assert typeset.pdf.startswith(b"%PDF")
        assert len(typeset.pages) == 1
        assert typeset.pages[0].startswith(b"\x89PNG")
        assert typeset.type_size == 9.96

    def test_its_source_compiles_somewhere_else(self, made, tmp_path):
        with zipfile.ZipFile(io.BytesIO(made[1].source)) as archive:
            archive.extractall(tmp_path)
        command = shlex.split((tmp_path / "README.txt").read_text())
        subprocess.run(
            command, cwd=tmp_path, check=True, capture_output=True, timeout=90
        )
        assert (tmp_path / "cv.pdf").read_bytes().startswith(b"%PDF")

    @pytest.mark.skipif(not shutil.which("pdftotext"), reason="needs pdftotext")
    def test_marks_in_the_data_print_as_they_are(self, made, tmp_path):
        (tmp_path / "cv.pdf").write_bytes(made[1].pdf)
        command = ["pdftotext", "-layout", str(tmp_path / "cv.pdf"), "-"]
        typed = subprocess.run(command, capture_output=True, text=True, check=True)
        assert EVERY_MARK in typed.stdout


@pytest.mark.parametrize("layout", Layout)
def test_a_character_no_font_has_is_an_error_and_not_a_blank(layout):
    if missing := missing_program(layout):
        pytest.skip(f"needs {missing}, which this machine lacks")
    with pytest.raises(TypesettingError):
        typeset_two_page(content_of(spec_with(summary="Speaks 漢字.")), layout)


def test_a_heading_prints_only_over_something(tmp_path):
    latex = two_page_latex(content_of(spec_with()), 1.0, pages=2)
    assert "Experience" in latex
    assert "Education" not in latex and "Skills" not in latex


class TestWebPage:
    def page(self, spec: TwoPageSpec, *, listed: bool = False) -> str:
        return two_page_html(
            content_of(spec), pdf_name="Ana.pdf", build="build-1", listed=listed
        )

    def test_says_what_the_pdf_says_and_links_it(self):
        html = self.page(spec_with(publications=["pub-a"]))
        for said in ("Ana Test", "Built a ranker.", "On Tests", 'href="Ana.pdf"'):
            assert said in html, f"{said} is not on the page"

    def test_text_of_the_data_is_never_markup(self):
        html = self.page(spec_with(summary="<script>alert(1)</script>"))
        assert "<script" not in html

    def test_only_a_listed_page_may_be_indexed(self):
        assert "noindex" in self.page(spec_with())
        assert "noindex" not in self.page(spec_with(), listed=True)

    def test_loads_nothing_from_another_place(self):
        html = self.page(spec_with())
        loaded = re.findall(r'(?:src=|url\()"?([^")]+)', html)
        assert loaded == ["fonts/inter.woff2", "fonts/plex-mono.woff2"]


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
