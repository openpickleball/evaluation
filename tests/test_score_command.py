# SPDX-License-Identifier: AGPL-3.0-or-later
"""The command open-eval score: its options, and what it tells the operator to do next."""

import argparse
import inspect
import shlex
from collections.abc import Callable
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FakeClock
from open_evaluation import score
from open_evaluation.cli import main
from open_evaluation.clock import utc_now
from open_evaluation.criteria import NOT_WORSE, SHIPS
from open_evaluation.intervals import RESAMPLES
from open_evaluation.package_index import ask_pypi
from open_evaluation.release import read_release
from score_repo import BRANCH, FEW, NOW, SCORE_TAG, ScorePlace, in_time, no_index
from test_release import RELEASE
from test_score_candidate import built, engine, engine_template, published, wheel_of

__all__ = ["built", "engine", "engine_template"]  # fixtures

type Run = Callable[..., tuple[int, str, str]]


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> Run:
    """Run the command with a clock, an index and few resamples that no option can give."""
    real = score.run_score

    def command(place: ScorePlace, *options: str, index: object = no_index) -> tuple[int, str, str]:
        place.assert_local()
        fixed = {"clock": FakeClock(NOW), "index": index, "resamples": FEW, "lock_times": in_time}
        monkeypatch.setattr(
            score, "run_score", lambda *args, **given: real(*args, **given, **fixed)
        )
        folders = ["--repo", place.repo, "--data", place.data, "--records", place.records]
        code = main(["score", *map(str, folders), "--cycle", "1", *options])
        return code, *capsys.readouterr()

    return command


def test_no_option_changes_the_clock_the_index_or_a_guard() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers()
    score.register(commands)
    actions = commands.choices["score"]._actions
    assert {name for action in actions for name in action.option_strings} == {
        "-h",
        "--help",
        "--repo",
        "--data",
        "--records",
        "--cycle",
        "--submitter-check",
        "--candidate-wheel",
        "--deviation",
    }
    [check] = [action for action in actions if action.dest == "submitter_check"]
    assert tuple(check.choices) == ("found", "nothing-found")
    defaults = {
        name: one.default for name, one in inspect.signature(score.run_score).parameters.items()
    }
    assert (defaults["clock"], defaults["index"], defaults["resamples"]) == (
        utc_now,
        ask_pypi,
        RESAMPLES,
    )


def test_the_command_gives_no_clock_index_or_resamples(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    given = {}

    def stand_in(*args: object, **options: object) -> None:
        given.update(options)
        raise score.ScoreError("seen")

    monkeypatch.setattr(score, "run_score", stand_in)
    folders = ["--repo", "a", "--data", "b", "--records", "c", "--cycle", "1"]
    assert main(["score", *folders]) == 2
    assert given == {"submitter_check": None, "candidate_wheel": None, "deviation": None}


@pytest.mark.parametrize("name", ["score", "score_sources", "score_export", "run_record"])
def test_no_environment_variable_is_read(name: str) -> None:
    text = (Path(score.__file__).parent / f"{name}.py").read_text()
    assert "environ" not in text
    assert "getenv" not in text


def test_the_first_run_says_where_the_list_is_and_how_to_go_on(
    scoring: ScorePlace, run: Run
) -> None:
    code, out, _ = run(scoring)
    assert code == 0
    assert str(scoring.records / "scores/cycle-01/run-1/submitters.csv") in out
    assert "No result was computed." in out
    assert "--submitter-check found" in out and "--submitter-check nothing-found" in out


def test_the_command_says_what_was_decided_and_what_comes_next(
    scoring: ScorePlace, run: Run
) -> None:
    scoring.look()
    code, out, _ = run(scoring, "--submitter-check", "nothing-found")
    lines = out.splitlines()
    assert code == 0
    assert lines[0] == "Cycle 1 is scored, and its result is public."
    assert f"tag: cycle-01-score at {scoring.remote()[SCORE_TAG]}" in lines
    assert "outcome: no_candidate" in lines
    # The printed commands work as they are.
    show, push, pull_request = (line.split(": ", 1)[1] for line in lines[-3:])
    assert git(scoring.repo, *shlex.split(show)[3:]).startswith("# Cycle 01")
    git(scoring.repo, *shlex.split(push)[3:])
    assert scoring.remote()[BRANCH] == git(scoring.repo, "rev-parse", BRANCH).strip()
    assert pull_request == (
        f"cd {scoring.repo} && gh pr create --base main --head score/cycle-01 "
        "--title 'Report on cycle 1' --body 'Refs #9'"
    )


@pytest.mark.usefixtures("built")
def test_a_ship_is_told_with_its_criteria_and_its_next_step(engine: ScorePlace, run: Run) -> None:
    wheel = wheel_of(engine)
    options = ("--submitter-check", "found", "--candidate-wheel", str(wheel))
    engine.look(candidate_wheel=wheel)
    _, out, _ = run(engine, *options, index=published(wheel))
    for sentence in (NOT_WORSE, SHIPS.format(rule="feature")):
        assert sentence in out
    assert "release.json" in out and "before any later window is scored" in out
    # A run that only finishes says it too, from the public record.
    _, out, _ = run(engine)
    assert "outcome: ships" in out
    assert "before any later window is scored" in out
    assert read_release(engine.repo / "release.json").engine_version == RELEASE.engine_version


def test_a_deviation_is_told_as_evidence_only(scoring: ScorePlace, run: Run) -> None:
    scoring.score()
    code, out, _ = run(scoring, "--submitter-check", "found", "--deviation", "To see it again.")
    assert code == 0
    assert "evidence only" in out
    assert "outcome" not in out
    assert "score/cycle-01-deviation-1" in out
    assert "--title 'Report on deviation 1 of cycle 1'" in out


def test_a_refusal_gives_a_message_and_a_code(scoring: ScorePlace, run: Run) -> None:
    scoring.to_main()
    code, out, error = run(scoring, "--submitter-check", "found")
    assert (code, out) == (2, "")
    assert "check out the tag cycle-01-lock" in error


@pytest.mark.parametrize("cycle", ["0", "x", "01"])
def test_a_cycle_is_a_whole_number(cycle: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["score", "--repo", ".", "--data", ".", "--records", ".", "--cycle", cycle])
    assert "whole number from 1" in capsys.readouterr().err
