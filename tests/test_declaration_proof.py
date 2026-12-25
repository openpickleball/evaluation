# SPDX-License-Identifier: AGPL-3.0-or-later
"""A declaration is final, so check-cycles compares a new one with what GitHub shows."""

import json
import re
import threading
from datetime import date, datetime
from pathlib import Path

import pytest

from conftest import git
from cycle_ends import activity, elsewhere, ended, must_not_ask, silent
from lock_repo import FIRST_LOCK, at
from open_evaluation import check_cycles as checked
from open_evaluation.cli import main
from open_evaluation.lock_times import LockTimeError, LockTimes, ask_github, parse_activity
from score_repo import SECOND_LOCK, ScorePlace
from test_lock_times import COMMIT, REF, event

LATE, OTHER = "locked late", "It cannot finish."
IN_TIME, TOO_LATE = activity({}), activity({1: FIRST_LOCK, 2: SECOND_LOCK})


def propose(place: ScorePlace, reason: str, cycle: int = 1) -> None:
    """Stand on the merge of a pull request that declares the cycle ended."""
    place.to_main()
    place.merge(ended(cycle, reason))


def compared(place: ScorePlace, answer: LockTimes) -> tuple[list[str], list[str]]:
    """The problems and the warnings of the declarations that the last merge brought."""
    found = checked.compare_with_github(place.repo, "HEAD^1", answer)
    return found.problems, found.warnings


# What the check says.


@pytest.mark.parametrize(
    ("answer", "reason", "words"),
    [
        (IN_TIME, LATE, "was in time"),
        (IN_TIME, OTHER, None),
        (TOO_LATE, LATE, None),
        (TOO_LATE, OTHER, 'exactly "locked late"'),
        (elsewhere, LATE, None),
        (elsewhere, OTHER, 'exactly "locked late"'),
        (silent, LATE, "nothing shows.*no answer.*[Rr]un this check again"),
        (ask_github, LATE, "nothing shows.*not on github.com.*[Rr]un this check again"),
    ],
)
def test_a_new_declaration_has_to_agree_with_github(
    answer: LockTimes, reason: str, words: str | None, scoring: ScorePlace
) -> None:
    propose(scoring, reason)
    problems, warnings = compared(scoring, answer)
    assert warnings == []
    if words is None:
        assert problems == []
    else:
        [problem] = problems
        assert problem.startswith("cycles/01/ended.json: ")
        assert re.search(words, problem)


@pytest.mark.parametrize("answer", [silent, ask_github])
def test_another_reason_passes_with_a_warning_while_nothing_shows_the_time(
    answer: LockTimes, scoring: ScorePlace
) -> None:
    propose(scoring, OTHER)
    problems, [warning] = compared(scoring, answer)
    assert problems == []
    assert "nothing shows when the lock of cycle 1 was published" in warning
    assert "final once it is merged" in warning and "run this check again before" in warning


@pytest.mark.parametrize(("reason", "count"), [(LATE, (1, 0)), (OTHER, (0, 1))])
def test_without_an_origin_there_is_no_clear_answer(
    reason: str, count: tuple[int, int], scoring: ScorePlace
) -> None:
    propose(scoring, reason)
    git(scoring.repo, "remote", "remove", "origin")
    problems, warnings = compared(scoring, must_not_ask)
    assert (len(problems), len(warnings)) == count


def test_a_slow_answer_is_given_up(scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch) -> None:
    done = threading.Event()

    def slow(address: str | None, ref: str, commit: str) -> datetime:
        done.wait(60)
        return at(date(2026, 1, 5))

    propose(scoring, OTHER)
    monkeypatch.setattr(checked, "ANSWER_WAIT", 0.2)
    _, [warning] = compared(scoring, slow)
    assert "no answer within 0.2 seconds" in warning
    done.set()


# What it asks.


def test_the_commit_and_the_date_come_from_the_tag(scoring: ScorePlace, tmp_path: Path) -> None:
    """CI has a clone with the tags, and no private record."""
    propose(scoring, LATE, cycle=2)
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(scoring.origin), str(clone))
    asked = []

    def answer(address: str | None, ref: str, commit: str) -> datetime:
        asked.append((address, ref, commit))
        return at(SECOND_LOCK, 10)

    found = checked.compare_with_github(clone, "HEAD^1", answer)
    assert (found.problems, found.warnings) == ([], [])
    tag = scoring.remote()["refs/tags/cycle-02-lock"]
    assert asked == [(str(scoring.origin), "refs/heads/lock/cycle-02", tag)]


@pytest.mark.parametrize(("cycle", "reason"), [(1, "Locked  late"), (7, LATE)])
def test_only_a_declaration_that_can_count_is_asked_about(
    cycle: int, reason: str, scoring: ScorePlace
) -> None:
    propose(scoring, reason, cycle)
    assert len(checked.check_cycles(scoring.repo, "HEAD^1")) == 1
    assert compared(scoring, must_not_ask) == ([], [])


def test_one_that_is_on_main_is_not_asked_about_again(scoring: ScorePlace) -> None:
    propose(scoring, OTHER)
    scoring.merge({"another.md": "Something else.\n"})
    assert compared(scoring, must_not_ask) == ([], [])


def test_a_cycle_with_its_result_is_not_asked_about(scored_place: ScorePlace) -> None:
    propose(scored_place, OTHER)
    git(scored_place.repo, "fetch", "-q", "--tags", "origin")
    assert compared(scored_place, must_not_ask) == ([], [])


COMMAND = ["check-cycles", "--base", "HEAD^1", "--repo"]


def test_the_command_ends_with_the_warning(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The remote is a folder, so the real question ends before the network.
    propose(scoring, OTHER)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    capsys.readouterr()
    assert main([*COMMAND, str(scoring.repo)]) == 0
    valid, warning = capsys.readouterr().out.splitlines()
    assert valid.startswith("The cycle files are valid")
    assert warning.startswith("WARNING: cycles/01/ended.json: nothing shows")


def test_the_warning_comes_after_the_problems_too(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    scoring.to_main()
    scoring.merge({**ended(1, OTHER), **ended(2, LATE), "cycles/notes.md": "A note.\n"})
    capsys.readouterr()
    assert main([*COMMAND, str(scoring.repo)]) == 1
    said = capsys.readouterr()
    assert len(said.err.splitlines()) == 2 and "WARNING" not in said.err
    assert said.out.startswith("WARNING: cycles/01/ended.json: nothing shows")


def test_github_shows_the_warning_beside_the_result(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    propose(scoring, OTHER)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    capsys.readouterr()
    assert main([*COMMAND, str(scoring.repo)]) == 0
    assert capsys.readouterr().out.splitlines()[-1].startswith("::warning::WARNING: cycles/01/")


def test_the_help_says_that_github_is_asked(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["check-cycles", "--help"])
    told = " ".join(capsys.readouterr().out.split())
    assert "nothing is asked of the remote" not in told and "GitHub" in told


# Its answer.


@pytest.mark.parametrize("moment", ["0001-01-01T00:00:00+14:00", "9999-12-31T23:59:59-14:00"])
def test_a_time_that_no_calendar_has_is_an_answer_of_another_form(moment: str) -> None:
    with pytest.raises(LockTimeError, match="not of the expected form"):
        parse_activity(json.dumps([event(timestamp=moment)]).encode(), REF, COMMIT)
