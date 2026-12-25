# SPDX-License-Identifier: AGPL-3.0-or-later
"""When a run on what the lock fixed has made its report, and a declaration beside it."""

from collections.abc import Callable
from pathlib import Path

import pytest

from conftest import git
from cycle_ends import ended
from open_evaluation import score
from open_evaluation.ended import finished_run
from open_evaluation.paths import GitError
from open_evaluation.publish import IdentifierError
from open_evaluation.records import Records
from open_evaluation.score import ScoreError
from score_repo import SCORE_TAG, ScorePlace
from test_ended_cycles_scored import REASON, stop_a_run


def score_while(
    place: ScorePlace, action: Callable[[], object], error: type[Exception], words: str
) -> Path:
    """Score cycle 1, have this happen while it computes, and give the folder of the run."""
    place.look()
    real = score.build_cycle_data

    def then(*args: object, **given: object) -> object:
        action()
        return real(*args, **given)

    with pytest.MonkeyPatch.context() as patch, pytest.raises(error, match=words):
        patch.setattr(score, "build_cycle_data", then)
        place.score()
    return place.store.run_folder(1, len(place.runs()))


def left_nothing(folder: Path) -> bool:
    """Whether a run has no report, and nothing that says that the locked code failed."""
    left = {path.name for path in folder.rglob("*") if path.is_file()}
    return left == {"run.json", "submitters.csv"}


@pytest.mark.parametrize("reason", [REASON, "locked late"])
def test_the_run_writes_no_report(reason: str, scoring: ScorePlace) -> None:
    folder = score_while(
        scoring,
        lambda: scoring.merge(ended(1, reason), pull=False),
        ScoreError,
        "cycles/01/ended.json.*while this run computed",
    )
    assert left_nothing(folder)
    # So the declaration counts from its merge on.
    with pytest.raises(ScoreError, match="ended without a result|never counts"):
        scoring.score()
    assert SCORE_TAG not in scoring.remote()


def test_a_lost_connection_is_no_failure_of_the_locked_code(scoring: ScorePlace) -> None:
    away = str(scoring.folder / "away.git")
    folder = score_while(
        scoring,
        lambda: git(scoring.repo, "remote", "set-url", "origin", away),
        GitError,
        "away.git",
    )
    assert left_nothing(folder)
    git(scoring.repo, "remote", "set-url", "origin", str(scoring.origin))
    assert scoring.score().record is not None


def test_a_declaration_beside_an_earlier_finished_run_stops_nothing(scoring: ScorePlace) -> None:
    stop_a_run(scoring, "_push", ScoreError("the push failed"))
    # The run goes on to its last check, which sees that main moved, and can then be repeated.
    folder = score_while(
        scoring,
        lambda: scoring.merge(ended(1, REASON), pull=False),
        ScoreError,
        "moved on origin",
    )
    assert (folder / "report/report.md").exists()
    assert scoring.score().record is not None


def test_a_declaration_of_a_late_lock_beside_a_finished_run_does_not_count(
    scoring: ScorePlace,
) -> None:
    """The run only started because GitHub showed the lock in time."""
    stop_a_run(scoring, "_push", ScoreError("the push failed"))
    scoring.merge(ended(1), pull=False)
    assert scoring.score().record is not None


# The report is the last file of a run.


def test_the_report_comes_after_every_other_file(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.look()
    real, there = Records.write_run_file, []

    def write(store: Records, cycle: int, run: int, name: str, data: bytes) -> None:
        if name == "report/report.md":
            folder = store.run_folder(cycle, run)
            there.extend(path.relative_to(folder).as_posix() for path in folder.rglob("*.*"))
        real(store, cycle, run, name, data)

    monkeypatch.setattr(Records, "write_run_file", write)
    scoring.score()
    folder = scoring.store.run_folder(1, 2)
    made = {path.relative_to(folder).as_posix() for path in folder.rglob("*.*")}
    # score.json follows, because it has the hash of the report.
    assert made - set(there) == {"report/report.md", "report/score.json"}
    assert "predictions-locked.csv" in there and "report/rows.csv" in there


@pytest.mark.parametrize("name", ["predictions-locked.csv", "published-sets.json"])
def test_a_run_that_fails_before_that_is_not_finished(
    name: str, scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.look()
    real = Records.write_run_file

    def write(store: Records, cycle: int, run: int, given: str, data: bytes) -> None:
        if given == name:
            raise OSError("the disk is full")
        real(store, cycle, run, given, data)

    with monkeypatch.context() as patch, pytest.raises(OSError, match="full"):
        patch.setattr(Records, "write_run_file", write)
        scoring.score()
    assert finished_run(scoring.store, 1) is None
    scoring.merge(ended(1, REASON), pull=False)
    with pytest.raises(ScoreError, match="ended without a result"):
        scoring.score()


def test_a_text_that_is_refused_leaves_no_file(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.look()
    real = score.render
    monkeypatch.setattr(
        score, "render", lambda result: real(result) | {"last.csv": "M-TEST-0000-0101\n"}
    )
    with pytest.raises(IdentifierError):
        scoring.score()
    folder = scoring.store.run_folder(1, 2)
    left = {path.name for path in folder.rglob("*") if path.is_file()}
    assert left == {"run.json", "submitters.csv", "failure.txt"}
