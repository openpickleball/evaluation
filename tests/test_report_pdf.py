# SPDX-License-Identifier: AGPL-3.0-or-later
"""The PDF of a report: the same words, the same bytes, and nothing that is private."""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path

import matplotlib
import pypdf
import pytest

from conftest import git
from lock_repo import TERM
from open_evaluation import report_pdf
from open_evaluation.check_cycles import check_cycles
from open_evaluation.cli import main
from open_evaluation.cycle_report import REPORT_FILE, render
from open_evaluation.publish import IdentifierError
from open_evaluation.report_blocks import ReportFormError
from open_evaluation.report_pdf import ReportPdfError, make_pdf
from open_evaluation.report_text import bullets, document, escape_outside, heading, paragraph, table
from open_evaluation.terms import (
    HASH_LIST,
    ForbiddenTermError,
    load_hashes,
    read_pdf,
    scan_repo,
    term_hash,
)
from report_data import deviation, result_of, with_candidate
from score_data import cycle_of
from score_repo import ScorePlace
from test_report_text import HOSTILE, shown

HASHES = frozenset({term_hash("quuxfrob"), term_hash("florp wibble")})
CODE = "P-TEST-0042"
CODES = frozenset({CODE})
DIGEST = "0123456789abcdef" * 4


def svg(*texts: str, width: int = 400, height: int = 100, more: str = "") -> bytes:
    """A small figure with a text on each of its lines, the last one at the bottom."""
    step = height / len(texts)
    lines = "".join(
        f'<text x="5" y="{step * number - 5}" font-family="DejaVu Sans" font-size="9">{one}</text>'
        for number, one in enumerate(texts, start=1)
    )
    size = f'width="{width}pt" height="{height}pt" viewBox="0 0 {width} {height}"'
    return f'<svg xmlns="http://www.w3.org/2000/svg" {size}>{lines}{more}</svg>'.encode()


def make(text: str | bytes, figures: Mapping[str, bytes] | None = None) -> bytes:
    with tempfile.TemporaryDirectory() as made:
        folder = Path(made)
        (folder / REPORT_FILE).write_bytes(text.encode() if isinstance(text, str) else text)
        for name, data in (figures or {}).items():
            (folder / name).write_bytes(data)
        return make_pdf(folder, codes=CODES, hashes=HASHES)


def squeezed(text: str) -> str:
    return "".join(text.split())


def text_of(data: bytes) -> str:
    """The text of a PDF without white space."""
    return squeezed(read_pdf(data)[0])


def pages_of(data: bytes) -> int:
    return len(pypdf.PdfReader(io.BytesIO(data)).pages)


def off_the_page(data: bytes) -> list[str]:
    """Each text that starts outside its page."""
    found = []
    for page in pypdf.PdfReader(io.BytesIO(data)).pages:
        width, height = page.mediabox.width, page.mediabox.height

        def look(text: str, cm: list[float], tm: list[float], *_: object) -> None:
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            if text.strip() and not (0 <= x <= width and 0 <= y <= height):  # noqa: B023
                found.append(text)

        page.extract_text(visitor_text=look)
    return found


SAMPLE = f"""# A sample report

**Status: a sample.** It has `code`, k\\_min and a hash, `{DIGEST}`.

## A part

- one
- **two**, and more

### A table

| Name | Value |
| --- | --- |
| a \\| b | `{DIGEST}` |
| second | 0.5 [0.25, 0.75] |

![A figure with two words](sample.svg)
"""
FIGURES = {"sample.svg": svg("first", "second")}


# The words.


def test_the_pdf_has_the_words_of_the_report_and_nothing_else() -> None:
    data = make(SAMPLE, FIGURES)
    assert text_of(data) == squeezed(
        f"A sample report Status: a sample. It has code, k_min and a hash, {DIGEST}. A part "
        f"\u2022 one \u2022 two, and more A table Name Value a | b {DIGEST} "
        "second 0.5 [0.25, 0.75] first second A figure with two words 1/1"
    )
    assert off_the_page(data) == []


@pytest.mark.parametrize("kind", ["plain", "candidate", "deviation", "few"])
def test_every_report_of_this_package_gets_a_pdf(kind: str) -> None:
    result = result_of()
    if kind == "few":
        result = replace(result, data=cycle_of([]), table=None, information=None)
    changed = {"candidate": with_candidate, "deviation": deviation}
    files = render(changed[kind](result) if kind in changed else result)
    figures = {name: text.encode() for name, text in files.items() if name.endswith(".svg")}
    assert bool(figures) == (kind != "few")
    data = make(files[REPORT_FILE], figures)
    assert off_the_page(data) == []


def test_hostile_text_is_only_text() -> None:
    typst_code = ('#read("report.json")', '#panic("x")', "$ x $ <label> @ref = title", '"it\'s" --')
    escaped = [escape_outside(one) for one in (*HOSTILE, *typst_code)]
    text = document(
        [
            heading(1, escaped[0]),
            *map(paragraph, escaped),
            bullets(escaped),
            table(["A", "B"], [[one, one] for one in escaped]),
        ]
    )
    data = make(text)
    for one in escaped:
        assert text_of(data).count(squeezed(shown(one))) >= 4
    assert not any("/Annots" in page for page in pypdf.PdfReader(io.BytesIO(data)).pages)


def test_a_header_that_is_repeated_is_no_other_word() -> None:
    rows = "\n".join(f"| {number} | text |" for number in range(120))
    data = make(f"# Title\n\n| Number | Words |\n| --- | --- |\n{rows}\n")
    assert pages_of(data) > 2
    assert text_of(data).count("NumberWords") == pages_of(data)


def test_a_hash_is_copied_as_it_is() -> None:
    cells = " | ".join([DIGEST] * 5)
    data = make(f"# Title\n\n| {' | '.join('ABCDE')} |\n|{' --- |' * 5}\n| {cells} |\n")
    text, _ = read_pdf(data)
    assert squeezed(text).count("0123456789abcdef") == 20
    # Each cell has several lines, so no hash runs into the next cell.
    assert DIGEST not in text
    assert off_the_page(data) == []


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('.join(" ")', '.slice(1).join(" ")'),
        ('.join(" ")', '.join(" and ")'),
        ("text(piece.text)", "text(lower(piece.text))"),
        ("image(one.file", 'text("x") + image(one.file'),
        ('numbering: "1 / 1"', "numbering: none"),
    ],
)
def test_a_layout_that_changes_a_word_is_refused(
    old: str, new: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout = report_pdf.LAYOUT.read_text()
    assert old in layout
    changed = tmp_path / "layout.typ"
    changed.write_text(layout.replace(old, new))
    monkeypatch.setattr(report_pdf, "LAYOUT", changed)
    with pytest.raises(ReportPdfError, match="not the words of report.md"):
        make(SAMPLE, FIGURES)


def test_a_layout_that_leaves_out_the_end_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout, every_block = report_pdf.LAYOUT.read_text(), "in report.blocks {"
    assert every_block in layout
    changed = tmp_path / "layout.typ"
    changed.write_text(layout.replace(every_block, "in report.blocks.slice(0, -1) {"))
    monkeypatch.setattr(report_pdf, "LAYOUT", changed)
    with pytest.raises(ReportPdfError, match="the end of the PDF has not the words of report.md"):
        make(SAMPLE, FIGURES)


def test_a_figure_with_a_text_that_is_not_drawn_is_refused() -> None:
    hidden = {"sample.svg": svg("first", more='<text display="none">more</text>')}
    with pytest.raises(ReportPdfError, match="not the words of report.md"):
        make(SAMPLE, hidden)


@pytest.mark.parametrize(
    "more",
    ['<image href="planted.png" width="9" height="9"/>', "<foreignObject>words</foreignObject>"],
)
def test_a_figure_with_a_part_that_cannot_be_checked_is_refused(more: str) -> None:
    with pytest.raises(ReportPdfError, match="sample.svg.*cannot be checked"):
        make(SAMPLE, {"sample.svg": svg("a", more=more)})


@pytest.mark.parametrize("data", [b"no figure", b"\xff\xfe", b"<svg/>"])
def test_a_file_that_is_no_figure_is_refused(data: bytes) -> None:
    with pytest.raises(ReportPdfError, match="sample.svg"):
        make(SAMPLE, {"sample.svg": data})


def test_a_character_that_no_font_has_is_refused() -> None:
    with pytest.raises(ReportPdfError, match="cannot be made"):
        make("# Title\n\nA word \u0e01\n")


def test_a_report_that_is_not_utf_8_is_refused() -> None:
    with pytest.raises(ReportPdfError, match="UTF-8"):
        make(b"# Title \xff\n")


def test_a_form_that_no_report_has_is_refused_with_its_line() -> None:
    with pytest.raises(ReportFormError, match="line 3"):
        make("# Title\n\n1. one\n")


# What does not fit.


def test_a_table_that_cannot_fit_is_refused() -> None:
    wide = " | ".join(["wordwordwordword"] * 30)
    text = f"# Title\n\n| {wide} |\n|{' --- |' * 30}\n| {wide} |\n"
    with pytest.raises(ReportPdfError, match="a table is too wide for the page"):
        make(text)


def test_a_header_that_fills_a_page_is_refused() -> None:
    words = "word " * 3000
    with pytest.raises(ReportPdfError, match="the header of a table is too tall"):
        make(f"# Title\n\n| {words.strip()} |\n| --- |\n| a |\n")


def test_a_tall_figure_is_made_smaller_until_it_fits_with_its_words() -> None:
    data = make(SAMPLE, {"sample.svg": svg("top", "bottom", height=3000)})
    assert pages_of(data) == 2
    assert off_the_page(data) == []
    last = pypdf.PdfReader(io.BytesIO(data)).pages[1].extract_text()
    assert squeezed(last) == "topbottomAfigurewithtwowords2/2"


def test_the_words_of_a_figure_that_fill_a_page_are_refused() -> None:
    text = SAMPLE.replace("A figure with two words", ("word " * 3000).strip())
    with pytest.raises(ReportPdfError, match="the words of a figure are too long"):
        make(text, FIGURES)


# The same bytes.

_MAKE = """
import sys
from pathlib import Path
from open_evaluation.report_pdf import make_pdf
sys.stdout.buffer.write(make_pdf(Path(sys.argv[1]), codes=(), hashes={"0" * 64}))
"""


def test_two_processes_in_other_places_and_times_give_the_same_bytes(tmp_path: Path) -> None:
    folder = tmp_path / "report"
    folder.mkdir()
    (folder / "report.md").write_text(SAMPLE)
    (folder / "sample.svg").write_bytes(FIGURES["sample.svg"])

    def run(name: str, zone: str, epoch: str) -> bytes:
        home = tmp_path / name
        home.mkdir()
        changes = {"HOME": str(home), "TZ": zone, "SOURCE_DATE_EPOCH": epoch}
        command = [sys.executable, "-c", _MAKE, str(folder)]
        return subprocess.run(
            command, cwd=home, env=os.environ | changes, capture_output=True, check=True
        ).stdout

    first = run("one", "UTC", "1")
    assert first.startswith(b"%PDF-")
    assert first == run("two", "Asia/Tokyo", "1900000000") == make(SAMPLE, FIGURES)


def test_the_pdf_has_no_date_and_only_its_title() -> None:
    data = make(SAMPLE, FIGURES)
    info = pypdf.PdfReader(io.BytesIO(data)).metadata
    assert info.title == "A sample report"
    assert info.author is None
    assert not [name for name in info if "Date" in name]
    assert b"Date>" not in data


# What must stay private.


@pytest.mark.parametrize("word", ["quuxfrob", "florp wibble"])
def test_a_term_in_the_report_is_refused(word: str) -> None:
    with pytest.raises(ForbiddenTermError, match="report.md: .* line 3") as caught:
        make(f"# Title\n\nSome {word} here.\n")
    assert word not in str(caught.value)


def test_a_term_or_code_in_a_figure_is_refused() -> None:
    with pytest.raises(ForbiddenTermError, match="sample.svg"):
        make(SAMPLE, {"sample.svg": svg("quuxfrob")})
    with pytest.raises(IdentifierError, match="sample.svg"):
        make(SAMPLE, {"sample.svg": svg(CODE)})


def test_a_term_or_code_in_the_name_of_a_figure_is_refused_without_the_name() -> None:
    for name, error in (("quuxfrob", ForbiddenTermError), (CODE, IdentifierError)):
        with pytest.raises(error, match="report.md") as caught:
            make(f"# Title\n\n![Words]({name}.svg)\n", {f"{name}.svg": svg("a")})
        assert name not in str(caught.value)


def test_a_code_in_the_report_is_refused() -> None:
    with pytest.raises(IdentifierError, match="report.md") as caught:
        make(f"# Title\n\nThe player {CODE} won.\n")
    assert CODE not in str(caught.value)


def test_a_term_that_only_the_pdf_has_is_refused() -> None:
    # The figure ends with one word of it, and the words below begin with the other.
    text = SAMPLE.replace("A figure with", "Wibble with")
    with pytest.raises(ForbiddenTermError, match="report.pdf"):
        make(text, {"sample.svg": svg("a", "florp")})


def test_a_code_that_only_the_pdf_has_is_refused() -> None:
    text = SAMPLE.replace("A figure with", "0042 with")
    with pytest.raises(IdentifierError, match="report.pdf"):
        make(text, {"sample.svg": svg("a", "P-TEST")})


def test_a_term_that_the_end_of_a_line_joins_is_refused() -> None:
    # Wherever the lines end, some of them end at a hyphen.
    text = f"# Title\n\n{' '.join(['quux-frob'] * 200)}\n"
    with pytest.raises(ForbiddenTermError, match="report.pdf"):
        make(text)


def test_a_term_in_the_title_is_refused() -> None:
    with pytest.raises(ForbiddenTermError):
        make("# The quuxfrob\n\nText.\n")


# The stored hash.

KNOWN_TYPST = "0.15.2"
KNOWN_FONTS = {
    "DejaVuSans.ttf": "3fdf69cabf06049ea70a00b5919340e2ce1e6d02b0cc3c4b44fb6801bd1e0d22",
    "DejaVuSans-Bold.ttf": "b184b89e3c1075f22f6b71575b6fc20d4972b3cfd3b23322ca6fd596dcaef167",
}
KNOWN_PDF = "2250153563e638005e72ecf3efa355d0cad5c8b5a41c976c399bdecc6a120e81"


def _fonts() -> dict[str, str]:
    folder = Path(matplotlib.get_data_path()) / "fonts/ttf"
    return {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in KNOWN_FONTS}


@pytest.mark.skipif(
    version("typst") != KNOWN_TYPST or _fonts() != KNOWN_FONTS,
    reason="the stored hash is of another version of typst or of the DejaVu fonts",
)
def test_a_known_report_has_its_known_bytes() -> None:
    assert hashlib.sha256(make(SAMPLE, FIGURES)).hexdigest() == KNOWN_PDF


# The command.


@pytest.fixture
def scored(scored_place: ScorePlace) -> ScorePlace:
    """A place whose checkout is at the branch with its report."""
    git(scored_place.repo, "switch", "-q", "score/cycle-01")
    return scored_place


def pdf(place: ScorePlace, *options: str, cycle: int = 1) -> int:
    folders = ["--repo", str(place.repo), "--records", str(place.records)]
    return main(["pdf", *folders, "--cycle", str(cycle), *options])


def files_of(folder: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(folder).parts
    }


def test_the_command_adds_the_pdf_and_changes_nothing_else(
    scored: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    before, kept = files_of(scored.repo), files_of(scored.records)
    assert pdf(scored) == 0
    assert "cycles/01/report.pdf" in capsys.readouterr().out
    after = files_of(scored.repo)
    data = after.pop("cycles/01/report.pdf")
    assert (after, files_of(scored.records)) == (before, kept)
    assert text_of(data).startswith("Cycle01:evaluationreport")
    assert (scored.repo / "cycles/01/report.pdf").stat().st_mode & 0o777 == 0o644
    # A second run gives the same file.
    assert pdf(scored) == 0
    assert files_of(scored.repo)["cycles/01/report.pdf"] == data


def test_the_checks_of_a_pull_request_take_the_pdf(scored: ScorePlace) -> None:
    assert pdf(scored) == 0
    git(scored.repo, "add", "cycles/01/report.pdf")
    git(scored.repo, "commit", "-q", "-m", "Add the PDF")
    git(scored.repo, "fetch", "-q", "--tags", "origin")
    assert check_cycles(scored.repo, "origin/main") == []
    result = scan_repo(scored.repo, load_hashes(scored.repo / HASH_LIST))
    assert result.problems == []
    assert not [one for one in result.not_checked if "report.pdf" in one]


def test_a_deviation_has_its_own_pdf(scored: ScorePlace) -> None:
    scored.to_tag()
    scored.score(deviation="To see it again.")
    git(scored.repo, "switch", "-q", "score/cycle-01-deviation-1")
    assert pdf(scored, "--deviation", "1") == 0
    folder = scored.repo / "cycles/01/deviation-1"
    assert "Toseeitagain." in text_of((folder / "report.pdf").read_bytes())
    assert not (scored.repo / "cycles/01/report.pdf").exists()


@pytest.mark.parametrize("old", [None, b"an older PDF"])
@pytest.mark.parametrize(
    ("added", "code", "message"),
    [
        (f"\nSome {TERM} here.\n", 1, "forbidden term"),
        ("\nThe player P-TEST-0001 won.\n", 1, "holds 1 code"),
        ("\n1. A numbered list\n", 1, "line [0-9]+: "),
        ("\nA word \u0e01\n", 1, "cannot be made"),
    ],
)
def test_a_failed_run_writes_nothing(
    scored: ScorePlace,
    capsys: pytest.CaptureFixture[str],
    old: bytes | None,
    added: str,
    code: int,
    message: str,
) -> None:
    folder = scored.repo / "cycles/01"
    with (folder / REPORT_FILE).open("a") as report:
        report.write(added)
    if old is not None:
        (folder / "report.pdf").write_bytes(old)
    before = files_of(scored.repo)
    assert pdf(scored) == code
    out, error = capsys.readouterr()
    assert out == ""
    assert re.search(message, error)
    assert TERM not in error and "0001" not in error
    assert files_of(scored.repo) == before


def test_an_error_while_writing_leaves_the_old_pdf_and_no_other_file(
    scored: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    (scored.repo / "cycles/01/report.pdf").write_bytes(b"old")
    before = files_of(scored.repo)

    def fail(*_: object) -> None:
        raise OSError("the disk is full")

    monkeypatch.setattr("os.replace", fail)
    monkeypatch.setattr("pathlib.Path.replace", fail)
    assert pdf(scored) == 2
    assert files_of(scored.repo) == before


def test_without_the_report_the_command_names_the_branch(
    scored: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    scored.to_tag()
    assert pdf(scored) == 2
    assert "score/cycle-01 " in capsys.readouterr().err
    assert pdf(scored, "--deviation", "2") == 2
    assert "score/cycle-01-deviation-2 " in capsys.readouterr().err


def test_a_missing_hash_list_is_an_error(
    scored: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    (scored.repo / HASH_LIST).unlink()
    assert pdf(scored) == 2
    assert "there is no hash list" in capsys.readouterr().err
    assert not (scored.repo / "cycles/01/report.pdf").exists()


def test_a_cycle_that_these_records_do_not_have_is_refused(
    scored: ScorePlace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = tmp_path / "other-records"
    other.mkdir()
    assert main(["pdf", "--repo", str(scored.repo), "--records", str(other), "--cycle", "1"]) == 2
    assert "no finished lock record" in capsys.readouterr().err
    assert not (scored.repo / "cycles/01/report.pdf").exists()


# Codes that nobody can know, the commit, and pictures in a figure.


def check_refused(place: ScorePlace, *options: str) -> None:
    """The command writes nothing and changes nothing."""
    before = files_of(place.repo), files_of(place.records)
    assert pdf(place, *options) == 2
    assert (files_of(place.repo), files_of(place.records)) == before


def test_without_the_run_that_made_the_report_there_is_no_pdf(
    scored: ScorePlace, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # As in an old copy of the records, whose codes lack those of the scored export.
    (scored.records / "scores").rename(tmp_path / "away")
    check_refused(scored)
    assert "have no run that made cycles/01/report.md" in capsys.readouterr().err


def test_a_result_on_another_export_than_every_run_gets_no_pdf(
    scored: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    path = scored.repo / "cycles/01/score.json"
    record = json.loads(path.read_text())
    path.write_text(json.dumps(record | {"matches_sha256": "e" * 64, "data_version": "e" * 12}))
    check_refused(scored)
    assert "have no run that made cycles/01/report.md" in capsys.readouterr().err


@pytest.mark.parametrize("data", [None, b"{}"])
def test_a_result_without_a_good_score_json_gets_no_pdf(
    scored: ScorePlace, capsys: pytest.CaptureFixture[str], data: bytes | None
) -> None:
    path = scored.repo / "cycles/01/score.json"
    path.unlink()
    if data is not None:
        path.write_bytes(data)
    check_refused(scored)
    assert "score.json" in capsys.readouterr().err


def test_a_deviation_without_its_run_gets_no_pdf(
    scored: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copytree(scored.repo / "cycles/01", scored.repo / "cycles/01/deviation-2")
    check_refused(scored, "--deviation", "2")
    assert "have no run that made cycles/01/deviation-2/report.md" in capsys.readouterr().err


def test_a_report_whose_export_is_gone_gets_no_pdf(
    scored: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    scored.delete_exports()
    check_refused(scored)
    assert "deleted" in capsys.readouterr().err


def test_the_printed_commit_has_the_report_that_the_pdf_was_made_from(
    scored: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = scored.repo / "cycles/01"
    with (folder / REPORT_FILE).open("a") as report:
        report.write("\nA late edit.\n")
    assert pdf(scored) == 0
    [command] = [
        line.removeprefix("commit: ")
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("commit: ")
    ]
    names = ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL")
    identity = {name: "test@example.org" for name in names}
    subprocess.run(
        command, shell=True, cwd="/", env=os.environ | identity, capture_output=True, check=True
    )
    changed = git(scored.repo, "show", "--name-only", "--format=", "HEAD").split()
    assert changed == ["cycles/01/report.md", "cycles/01/report.pdf"]
    assert git(scored.repo, "status", "--porcelain") == ""


def test_a_figure_with_a_picture_in_a_filter_is_refused() -> None:
    picture = '<filter id="f"><feImage href="data:image/png;base64,AAAA"/></filter>'
    with pytest.raises(ReportPdfError, match="sample.svg.*cannot be checked"):
        make(SAMPLE, {"sample.svg": svg("a", more=picture)})


# Rows of a table that need several lines.

MARGIN = 0.9 * 72


def words(tag: str, count: int) -> str:
    return " ".join(f"{tag}{number}" for number in range(count))


def in_the_margin(data: bytes) -> list[str]:
    """Each text below the last line of its page, but for the number of the page."""
    found = []
    pages = pypdf.PdfReader(io.BytesIO(data)).pages
    for number, page in enumerate(pages, start=1):
        low = []

        def look(text: str, cm: list[float], tm: list[float], *_: object) -> None:
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            if text.strip() and y < MARGIN:
                low.append(text)  # noqa: B023

        page.extract_text(visitor_text=look)
        if squeezed("".join(low)) != f"{number}/{len(pages)}":
            found += low
    return found


def test_a_row_with_long_cells_is_whole_wherever_the_table_starts() -> None:
    rows = "\n".join(f"| {words(f'L{row}x', 60)} | {words(f'R{row}y', 60)} |" for row in range(6))
    for lines in range(34):
        before = "".join(f"line {number}\n\n" for number in range(lines))
        data = make(f"# Title\n\n{before}| Left | Right |\n| --- | --- |\n{rows}\n")
        assert in_the_margin(data) == []


def one_row(count: int) -> str:
    return f"# Title\n\n| Left | Right |\n| --- | --- |\n| {words('w', count)} | short |\n"


def test_the_tallest_row_that_is_taken_is_whole_on_its_page() -> None:
    fits, too_tall = 100, 3000
    with pytest.raises(ReportPdfError, match="a row of a table is too tall for the page"):
        make(one_row(too_tall))
    while too_tall - fits > 1:
        middle = (fits + too_tall) // 2
        try:
            make(one_row(middle))
        except ReportPdfError:
            too_tall = middle
        else:
            fits = middle
    data = make(one_row(fits))
    assert in_the_margin(data) == []
    last = pypdf.PdfReader(io.BytesIO(data)).pages[-1].extract_text().split()
    assert "w0" in last and f"w{fits - 1}" in last
    # It nearly fills the page, so the limit is not lower than it has to be.
    assert fits > 700


def test_a_row_that_is_taller_than_a_page_writes_nothing(
    scored: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = scored.repo / "cycles/01"
    with (folder / REPORT_FILE).open("a") as report:
        report.write(f"\n{one_row(3000).removeprefix('# Title').strip()}\n")
    (folder / "report.pdf").write_bytes(b"old")
    before = files_of(scored.repo)
    assert pdf(scored) == 1
    assert "a row of a table is too tall for the page" in capsys.readouterr().err
    assert files_of(scored.repo) == before


def test_a_row_is_measured_in_the_size_in_which_it_is_drawn() -> None:
    # At the size of a paragraph this row would be taller than the page.
    data = make(one_row(960))
    assert in_the_margin(data) == []
    last = pypdf.PdfReader(io.BytesIO(data)).pages[-1].extract_text().split()
    assert "w0" in last and "w959" in last


# A term whose parts have different styles.

LONG = "abcdefg-abcdefg-abcdefg"  # it makes a word so long that a line can end inside it


@pytest.mark.parametrize("term", ["quux**frob**", "**quux**frob", "quux`frob`", "`quux`**frob**"])
def test_a_term_in_two_styles_is_refused_wherever_its_line_ends(term: str) -> None:
    # Without the check of the plain words, 58 to 61 gave a PDF.
    for padding in range(50, 91):
        with pytest.raises(ForbiddenTermError, match="report.md") as caught:
            make(f"# Title\n\nmmm {'x' * padding} {LONG}-{term} ends\n")
        assert "quux" not in str(caught.value) and "frob" not in str(caught.value)


@pytest.mark.parametrize("term", ["quux**frob**", "quux`frob`"])
def test_a_term_in_two_styles_in_a_cell_is_refused(term: str) -> None:
    for padding in range(1, 25):
        cell = f"{'x' * padding} {LONG}-{term}"
        row = " | ".join([cell] * 6)
        with pytest.raises(ForbiddenTermError, match="report.md"):
            make(f"# Title\n\n| {' | '.join('ABCDEF')} |\n|{' --- |' * 6}\n| {row} |\n")


def test_a_term_in_two_parts_of_a_figure_is_refused() -> None:
    drawn = svg("a", "quux<tspan>frob</tspan>", "b")
    with pytest.raises(ForbiddenTermError, match="report.md"):
        make(SAMPLE, {"sample.svg": drawn})


def test_a_term_in_two_styles_is_refused_before_anything_is_drawn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_: object, **__: object) -> None:
        raise AssertionError("a PDF was made")

    monkeypatch.setattr("typst.compile_with_warnings", fail)
    with pytest.raises(ForbiddenTermError, match="report.md"):
        make("# Title\n\nSome quux**frob** here.\n")
