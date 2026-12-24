# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a score says of its time, its repeats and its next commands is true when it is said."""

import os
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FakeClock
from open_evaluation import score
from open_evaluation.score_sources import ScoreError
from score_repo import BRANCH, FEW, MAIN, NOW, SCORE_TAG, ScorePlace
from test_score_command import Run, run
from test_score_deviation import change_method
from test_score_retry import fail_push

__all__ = ["run"]  # a fixture


def test_a_locked_run_is_repeated_with_the_same_resamples_only(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match="does not show"):
        fail_push(patch, push=False, ask=True)
        scoring.score()
    before = scoring.state()
    with pytest.raises(ScoreError, match=f"run 2.*{FEW} resamples"):
        scoring.score(resamples=FEW + 1)
    assert scoring.state() == before
    scoring.score()


def test_a_score_that_runs_over_midnight_is_not_pushed(scoring: ScorePlace) -> None:
    late = NOW.replace(hour=23, minute=59)
    before = scoring.remote()
    with pytest.raises(ScoreError, match="2027-04-13.*Run score again"):
        scoring.score(clock=FakeClock(late, on_call=2, then=late + timedelta(minutes=2)))
    assert scoring.remote() == before
    scored = scoring.score(clock=FakeClock(late + timedelta(minutes=2)))
    assert str(scored.record.decided_at.date()) == "2027-04-14"


def test_a_result_that_appears_during_a_deviation_stops_its_report(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = score.build_table

    def late(*args: object) -> object:
        git(scoring.origin, "update-ref", SCORE_TAG, MAIN)
        return real(*args)

    scoring.fail_locked()
    change_method(scoring)
    monkeypatch.setattr(score, "build_table", late)
    with pytest.raises(ScoreError, match="result of cycle 1.*Run score again"):
        scoring.score(deviation="Why.")
    assert f"{BRANCH}-deviation-1" not in scoring.state()["refs"]


def test_the_printed_commands_work_from_any_folder(
    scoring: ScorePlace, run: Run, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    scoring.look()
    monkeypatch.chdir(scoring.folder)
    relative = ScorePlace(Path())
    monkeypatch.setattr(ScorePlace, "assert_local", lambda self: None)
    _, out, _ = run(relative, "--submitter-check", "found")
    show, _, pull_request = (line.split(": ", 1)[1] for line in out.splitlines()[-3:])
    programs = tmp_path / "programs"
    programs.mkdir()
    (programs / "gh").write_text('#!/bin/sh\npwd -P\necho "$@"\n')
    (programs / "gh").chmod(0o755)
    path = {"PATH": f"{programs}:{os.environ['PATH']}"}

    def shell(command: str) -> str:
        return subprocess.run(
            command, shell=True, cwd="/", env=path, capture_output=True, text=True, check=True
        ).stdout

    assert shell(show).startswith("# Cycle 01")
    where, given = shell(pull_request).splitlines()
    assert where == str(scoring.repo.resolve())
    assert given.startswith("pr create --base main --head score/cycle-01")
