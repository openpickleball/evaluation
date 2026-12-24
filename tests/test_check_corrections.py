# SPDX-License-Identifier: AGPL-3.0-or-later
"""CI's check of the pull request that brings a corrected lock record to main."""

from pathlib import Path

import pytest

from conftest import git
from proposal import FIRST_RECORD, REPORT, Proposals, locked_files, release_text
from test_score_record import LOCKED

FIRST, SECOND = "cycles/01/lock-r1.md", "cycles/01/lock-r2.md"


@pytest.fixture
def proposals(repo: Path) -> Proposals:
    """A repository whose first cycle is locked, merged, and corrected on a branch."""
    git(repo, "commit", "-q", "--allow-empty", "-m", "Start")
    git(repo, "branch", "-M", "main")
    place = Proposals(repo)
    place.merge({"release.json": release_text(LOCKED), "cycles/README.md": "About.\n"})
    place.lock()
    correct(place, 1)
    return place


def correct(place: Proposals, number: int) -> None:
    """Tag a correction as relock does: on the tag before it, with its one file."""
    before = "cycle-01-lock" if number == 1 else f"cycle-01-lock-r{number - 1}"
    commit = place.commit({f"cycles/01/lock-r{number}.md": f"Correction {number}.\n"}, before)
    place.tag(f"cycle-01-lock-r{number}", commit)


def test_the_file_of_a_corrections_tag_passes(proposals: Proposals) -> None:
    files = {FIRST: "Correction 1.\n"}
    # As a merge commit and as a squash, whose commit the tag does not name.
    assert proposals.problems(files) == []
    proposals.merge(files)
    assert proposals.problems({"cycles/README.md": "More.\n"}) == []
    correct(proposals, 2)
    assert proposals.problems({SECOND: "Correction 2.\n"}) == []


def test_a_correction_can_come_with_the_pull_request_of_its_lock(repo: Path) -> None:
    git(repo, "commit", "-q", "--allow-empty", "-m", "Start")
    git(repo, "branch", "-M", "main")
    place = Proposals(repo)
    place.merge({"release.json": release_text(LOCKED)})
    place.tag("cycle-01-lock", place.commit(locked_files(1)))
    correct(place, 1)
    assert place.problems(locked_files(1) | {FIRST: "Correction 1.\n"}) == []


def test_a_correction_without_its_tag_is_found(proposals: Proposals) -> None:
    [problem] = proposals.problems({SECOND: "Correction 2.\n"})
    assert problem.startswith(f"{SECOND}: there is no tag cycle-01-lock-r2")
    assert "git fetch --tags" in problem


def test_a_correction_of_a_cycle_that_is_not_locked_is_found(proposals: Proposals) -> None:
    [problem] = proposals.problems({"cycles/02/lock-r1.md": "x\n"})
    assert problem.startswith("cycles/02/lock-r1.md: there is no tag cycle-02-lock-r1")


def test_a_correction_with_another_text_is_found(proposals: Proposals) -> None:
    [problem] = proposals.problems({FIRST: "Correction 1. \n"})
    assert problem.startswith(f"{FIRST}: ")
    assert "cycle-01-lock-r1" in problem


@pytest.mark.parametrize("text", ["Correction 1. \n", None])
def test_a_merged_correction_can_neither_change_nor_go_away(
    text: str | None, proposals: Proposals
) -> None:
    proposals.merge({FIRST: "Correction 1.\n"})
    [problem] = proposals.problems({FIRST: text})
    assert problem.startswith(f"{FIRST}: ")
    assert "neither change nor go away" in problem
    # A moved tag does not make the change right.
    if text is not None:
        git(proposals.repo, "tag", "-f", "cycle-01-lock-r1", "HEAD")
        assert len(proposals.problems({FIRST: text})) == 1


@pytest.mark.parametrize(
    "name", ["lock-r01.md", "lock-r0.md", "lock-r.md", "lock-r1.txt", "lock-r1b.md", "lock-1.md"]
)
def test_any_other_name_is_refused_as_before(name: str, proposals: Proposals) -> None:
    proposals.tag(f"cycle-01-{name.removesuffix('.md')}", "cycle-01-lock-r1")
    [problem] = proposals.problems({f"cycles/01/{name}": "Correction 1.\n"})
    assert problem.startswith(f"cycles/01/{name}: there is no tag cycle-01-score")


def test_a_correction_is_no_file_of_a_report(proposals: Proposals) -> None:
    """It can merge before the score, with the report, and long after it."""
    correction = {FIRST: "Correction 1.\n"}
    score = proposals.score(FIRST_RECORD)
    report = score | {f"cycles/01/{name}": text for name, text in REPORT.items()}
    assert proposals.problems(correction) == []
    assert proposals.problems(report | correction) == []
    proposals.merge(report)
    assert proposals.problems(correction) == []
