# SPDX-License-Identifier: AGPL-3.0-or-later
"""CI's check of the files of a scored cycle, against its score tag and against main."""

from dataclasses import replace
from pathlib import Path

import pytest

from conftest import git
from open_evaluation.score_record import score_record_bytes
from proposal import FIRST_RECORD, REPORT, Proposals, release_text
from test_score_record import LOCKED, NO_CANDIDATE

SCORE = "cycles/01/score.json"
FILES = {f"cycles/01/{name}": text for name, text in REPORT.items()}


@pytest.fixture
def proposals(repo: Path) -> Proposals:
    """A repository whose first cycle is locked, and merged."""
    git(repo, "commit", "-q", "--allow-empty", "-m", "Start")
    git(repo, "branch", "-M", "main")
    place = Proposals(repo)
    place.merge({"release.json": release_text(LOCKED), "cycles/README.md": "About.\n"})
    place.lock()
    return place


# A cycle with no score tag.


@pytest.mark.parametrize(
    "name",
    [
        "score.json",
        "report.md",
        "rows.csv",
        "report.pdf",
        "engine-release.json",
        "deviation-1",
        "deviation-0/report.md",
        "deviation-01/report.md",
        "deviation-x/report.md",
        "deviation-1b/report.md",
        "notes/plan.md",
        "Notes.md",
    ],
)
def test_a_cycle_without_a_score_has_no_other_file(name: str, proposals: Proposals) -> None:
    [problem] = proposals.problems({f"cycles/01/{name}": "x\n"})
    assert problem.startswith(f"cycles/01/{name}: there is no tag cycle-01-score")
    assert "git fetch --tags" in problem


def test_a_cycle_without_a_score_can_have_deviations(proposals: Proposals) -> None:
    files = {f"cycles/01/deviation-{k}/{name}": "x\n" for k in (1, 12) for name in REPORT}
    assert proposals.problems(files) == []


# A cycle with a score tag.


def test_the_record_and_the_report_of_a_score_pass(proposals: Proposals) -> None:
    score = proposals.score()
    assert proposals.problems({}) == []
    assert proposals.problems(score) == []
    assert proposals.problems(score | FILES) == []
    assert proposals.problems(score | FILES | {"cycles/01/report.pdf": "A PDF.\n"}) == []
    assert proposals.problems(score | FILES | {"cycles/01/deviation-1/report.md": "x\n"}) == []


def test_the_report_can_get_another_wording_before_it_merges(proposals: Proposals) -> None:
    files = proposals.score() | FILES
    assert proposals.problems(files | {"cycles/01/report.md": "# Better words\n"}) == []


def test_a_record_must_be_the_one_of_its_tag(proposals: Proposals) -> None:
    files = proposals.score() | FILES
    other = replace(FIRST_RECORD, scored_matches=401)
    for text in (score_record_bytes(other).decode(), files[SCORE] + "\n", "{}"):
        [problem] = proposals.problems(files | {SCORE: text})
        assert problem.startswith(f"{SCORE}: ")
        assert "cycle-01-score" in problem


def test_a_report_without_its_record_is_found(proposals: Proposals) -> None:
    proposals.score()
    [problem] = proposals.problems(FILES)
    assert problem.startswith("cycles/01: ")
    assert "no score.json" in problem


@pytest.mark.parametrize("name", FILES)
def test_a_report_in_parts_is_found(name: str, proposals: Proposals) -> None:
    files = proposals.score() | FILES
    del files[name]
    [problem] = proposals.problems(files)
    assert problem.startswith(f"{name}: ")
    assert "score.json names it" in problem


@pytest.mark.parametrize("name", ["rows.csv", "calibration.svg"])
def test_a_table_or_figure_with_other_numbers_is_found(name: str, proposals: Proposals) -> None:
    files = proposals.score() | FILES | {f"cycles/01/{name}": "changed\n"}
    [problem] = proposals.problems(files)
    assert problem.startswith(f"cycles/01/{name}: ")
    assert "sha256" in problem


@pytest.mark.parametrize("name", ["more.csv", "sub/rows.csv", "Report.pdf", "deviation-01/a.md"])
def test_a_file_that_the_record_does_not_name_is_found(name: str, proposals: Proposals) -> None:
    files = proposals.score() | FILES | {f"cycles/01/{name}": "x\n"}
    [problem] = proposals.problems(files)
    assert problem.startswith(f"cycles/01/{name}: ")
    assert "does not name" in problem


def test_a_score_tag_of_another_cycle_does_not_count(proposals: Proposals) -> None:
    proposals.score(replace(FIRST_RECORD, cycle=2))
    problems = proposals.problems(FILES)
    assert len(problems) == len(FILES)
    assert all("no tag cycle-01-score" in problem for problem in problems)


def test_a_score_tag_without_a_valid_record_is_named(proposals: Proposals) -> None:
    proposals.tag("cycle-01-score", proposals.commit({SCORE: "{}"}))
    # It stops nobody who does not touch that cycle.
    assert proposals.problems({}) == []
    [problem] = proposals.problems({SCORE: "{}"})
    assert problem.startswith("cycles/01: the tag cycle-01-score has no valid record")


def test_an_annotated_score_tag_is_read(proposals: Proposals) -> None:
    files = proposals.score()
    made = git(proposals.repo, "rev-parse", "cycle-01-score").strip()
    git(proposals.repo, "tag", "-f", "-a", "-m", "Score", "cycle-01-score", made)
    assert proposals.problems(files | FILES) == []


# What main has already.


@pytest.mark.parametrize("name", ["report.md", "score.json", "rows.csv", "report.pdf"])
@pytest.mark.parametrize("text", ["changed\n", None])
def test_a_published_file_neither_changes_nor_goes(
    name: str, text: str | None, proposals: Proposals
) -> None:
    proposals.merge(proposals.score() | FILES | {"cycles/01/report.pdf": "A PDF.\n"})
    problems = proposals.problems({f"cycles/01/{name}": text})
    published = [problem for problem in problems if "is published" in problem]
    assert [problem.partition(":")[0] for problem in published] == [f"cycles/01/{name}"]


@pytest.mark.parametrize("text", ["changed\n", None])
def test_a_published_deviation_neither_changes_nor_goes(
    text: str | None, proposals: Proposals
) -> None:
    name = "cycles/01/deviation-1/report.md"
    proposals.merge({name: "A report.\n"})
    [problem] = proposals.problems({name: text})
    assert problem.startswith(f"{name}: ")
    assert "is published" in problem


def test_a_whole_folder_that_goes_is_found(proposals: Proposals) -> None:
    proposals.merge(proposals.score() | FILES)
    folder = proposals.repo / "cycles/01"
    git(proposals.repo, "switch", "-q", "--detach", "main")
    gone = {f"cycles/01/{path.name}": None for path in folder.iterdir()}
    named = {problem.partition(":")[0] for problem in proposals.problems(gone)}
    assert named == gone.keys()


def test_a_pdf_can_follow_a_published_report(proposals: Proposals) -> None:
    proposals.merge(proposals.score() | FILES)
    assert proposals.problems({"cycles/01/report.pdf": "A PDF.\n"}) == []


def test_the_first_folder_is_checked_against_a_base_without_cycles(repo: Path) -> None:
    git(repo, "commit", "-q", "--allow-empty", "-m", "Start")
    git(repo, "branch", "-M", "main")
    place = Proposals(repo)
    assert place.problems({"cycles/README.md": "About.\n"}) == []
    files = place.score(replace(NO_CANDIDATE, cycle=1, files=FIRST_RECORD.files))
    assert place.problems(files | FILES) == []
    [problem] = place.problems(files | FILES | {"cycles/01/more.csv": "x\n"})
    assert problem.startswith("cycles/01/more.csv: ")
