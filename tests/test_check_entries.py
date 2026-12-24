# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the check of a pull request says about links, submodules, alike names and new files."""

from pathlib import Path

import pytest

from conftest import git
from open_evaluation.check_cycles import check_cycles
from open_evaluation.cli import main
from proposal import Proposals, release_text
from test_check_reports import FILES, proposals
from test_score_record import LOCKED, SHIP

__all__ = ["proposals"]  # a fixture

LINK, SUBMODULE = "120000", "160000"
REPORT = "cycles/01/report.md"
DEVIATION = "cycles/01/deviation-1"


def problems_with(place: Proposals, mode: str, name: str, target: str) -> list[str]:
    """What the check finds when one entry of the commit has this mode.

    target is the text of a link. It is put into the commit as it is, on any disk.
    """
    git(place.repo, "switch", "-q", "--detach", "main")
    if mode == SUBMODULE:
        held = git(place.repo, "rev-parse", "HEAD").strip()
    else:
        text = place.repo.parent / "target"
        text.write_text(target)
        held = git(place.repo, "hash-object", "-w", "--no-filters", str(text)).strip()
    git(place.repo, "update-index", "--add", "--cacheinfo", f"{mode},{held},{name}")
    git(place.repo, "commit", "-qm", "Change an entry")
    return check_cycles(place.repo, "HEAD^1")


def assert_named(problems: list[str], name: str) -> None:
    assert any(
        problem.startswith(f"{name}: ") and "regular file" in problem for problem in problems
    ), problems


# Links and submodules.


def test_a_report_that_is_a_link_is_found(proposals: Proposals) -> None:
    """Its text could then change without any change in the cycle's folder."""
    proposals.merge(proposals.score() | {"docs/a.md": "# Cycle\n"})
    report = {name: text for name, text in FILES.items() if name != REPORT}
    git(proposals.repo, "branch", "-f", "main", proposals.commit(report))
    assert_named(problems_with(proposals, LINK, REPORT, "../../docs/a.md"), REPORT)


def test_a_link_in_a_deviation_is_found(proposals: Proposals) -> None:
    name = f"{DEVIATION}/report.md"
    assert_named(problems_with(proposals, LINK, name, "../../../docs/a.md"), name)


def test_a_published_file_that_becomes_a_link_is_found(proposals: Proposals) -> None:
    """The bytes of the entry are the same, so only its mode tells."""
    text = "../../docs/a.md"
    proposals.merge(proposals.score() | FILES | {REPORT: text})
    assert_named(problems_with(proposals, LINK, REPORT, text), REPORT)


@pytest.mark.parametrize("name", ["cycles/01/more", f"{DEVIATION}/more", "cycles/zz"])
def test_a_submodule_is_found(name: str, proposals: Proposals) -> None:
    assert_named(problems_with(proposals, SUBMODULE, name, ""), name)


def test_a_release_that_is_a_link_is_found(proposals: Proposals) -> None:
    problems = problems_with(proposals, LINK, "release.json", release_text(LOCKED))
    assert_named(problems, "release.json")


@pytest.mark.parametrize("mode", [LINK, SUBMODULE])
def test_a_cycles_folder_that_is_no_folder_is_found(mode: str, repo: Path) -> None:
    git(repo, "commit", "-q", "--allow-empty", "-m", "Start")
    git(repo, "branch", "-M", "main")
    assert_named(problems_with(Proposals(repo), mode, "cycles", "docs"), "cycles")


def test_an_executable_file_is_a_regular_one(proposals: Proposals) -> None:
    assert problems_with(proposals, "100755", f"{DEVIATION}/report.md", "x\n") == []


# Names that some disks take for one.


@pytest.mark.parametrize("name", ["Cycles/01/report.md", "RELEASE.json", "CYCLES"])
def test_a_second_name_at_the_top_in_another_case_is_found(name: str, proposals: Proposals) -> None:
    [problem] = proposals.problems({name: "x\n"})
    assert problem.startswith(f"{name.partition('/')[0]}: ")
    assert "only in case" in problem


@pytest.mark.parametrize(
    ("one", "other"),
    [
        (f"{DEVIATION}/report.md", f"{DEVIATION}/Report.md"),
        (f"{DEVIATION}/a/x.csv", f"{DEVIATION}/A/y.csv"),
    ],
)
def test_two_names_in_the_cycles_that_differ_only_in_case_are_found(
    one: str, other: str, proposals: Proposals
) -> None:
    [problem] = proposals.problems({one: "x\n", other: "y\n"})
    assert "only in case" in problem
    assert problem.startswith("cycles/01/deviation-1/")


# A published deviation.


def test_a_published_deviation_gains_only_a_pdf(proposals: Proposals) -> None:
    proposals.merge({f"{DEVIATION}/report.md": "A report.\n"})
    assert proposals.problems({f"{DEVIATION}/report.pdf": "A PDF.\n"}) == []
    assert proposals.problems({"cycles/01/deviation-2/report.md": "Another.\n"}) == []
    for name in (f"{DEVIATION}/more.csv", f"{DEVIATION}/sub/report.pdf"):
        [problem] = proposals.problems({name: "x\n"})
        assert problem.startswith(f"{name}: ")
        assert "is published" in problem


# Tags that were not fetched.


def test_a_pin_without_its_score_tag_says_to_fetch_the_tags(
    proposals: Proposals, capsys: pytest.CaptureFixture[str]
) -> None:
    [problem] = proposals.problems({"release.json": release_text(SHIP)})
    assert "git fetch --tags" in problem
    with pytest.raises(SystemExit):
        main(["check-cycles", "--help"])
    assert "git fetch --tags" in " ".join(capsys.readouterr().out.split())
