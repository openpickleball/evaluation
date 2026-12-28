# SPDX-License-Identifier: AGPL-3.0-or-later
"""No player can be read out of the rating shifts of a scored cycle."""

import csv
import hashlib
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from conftest import git, player
from lock_repo import Place
from open_evaluation.candidate import IN_REPOSITORY
from open_evaluation.codes import looks_like_code
from open_evaluation.release import read_release
from open_evaluation.score_sources import ScoreError
from open_evaluation.standin import generate
from retention_repo import run_command
from score_repo import ScorePlace, build_scoring, copy_scoring
from shift_cycles import (
    MANY,
    parameters_plan,
    public_files,
    real_parts,
    score_command,
)
from test_candidate import engine_candidate, make_wheel
from test_candidate_ratings import code_ratings, register
from test_lock import in_repository
from test_score_candidate import plan

ANSWER = ("--submitter-check", "nothing-found")


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch, no_flush: None) -> None:
    real_parts(monkeypatch)


@pytest.fixture(scope="module")
def shifted_template(lock_template: Place, tmp_path_factory: pytest.TempPathFactory) -> ScorePlace:
    folder = tmp_path_factory.mktemp("shifted")
    place = build_scoring(lock_template, folder, parameters_plan(lock_template, default_rating=3.6))
    place.write_export(MANY)
    return place


@pytest.fixture
def shifted(shifted_template: ScorePlace, tmp_path: Path) -> ScorePlace:
    return copy_scoring(shifted_template, tmp_path)


def names_a_player(text: str) -> bool:
    return "P-TEST" in text.upper()


def run_folder(place: ScorePlace) -> Path:
    [folder] = [path.parent for path in place.records.rglob("rating-movers.csv")]
    return folder


def test_a_scored_cycle_shows_no_player(
    shifted: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    assert score_command(shifted) == 0
    assert score_command(shifted, *ANSWER) == 0
    shown = capsys.readouterr()
    assert not names_a_player(f"{shown.out}{shown.err}")
    files = public_files(shifted, "score/cycle-01")
    report = files["cycles/01/report.md"]
    assert "## Rating shifts" in report
    assert "| Doubles | 40 |" in report
    # Two players have singles.
    assert "| Singles | fewer than 20 |" in report
    table = files["cycles/01/rating-shifts.csv"]
    assert table.startswith("format,measure,players,q1,median,q3,one_side_only,hidden\n")
    for name, text in files.items():
        assert not names_a_player(text), name
        assert "rating-movers" not in name and "rating-movers" not in text
    assert not looks_like_code(table)
    # The public record names both tables by their hashes.
    record = shifted.public_record()
    for name in ("rating-shifts.csv", "change-caps.csv"):
        digest = hashlib.sha256(files[f"cycles/01/{name}"].encode()).hexdigest()
        assert record.files[name] == digest


def test_the_largest_movers_go_with_the_export(
    shifted: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    assert score_command(shifted) == score_command(shifted, *ANSWER) == 0
    folder = run_folder(shifted)
    rows = list(csv.DictReader((folder / "rating-movers.csv").open()))
    assert {row["player"] for row in rows if row["format"] == "singles"} == {player(1), player(5)}
    assert sum(row["format"] == "doubles" for row in rows) == 20
    # Every export is past its 18 months by then.
    assert run_command(shifted, date(2028, 12, 4), "--delete") == 0
    assert "rating-movers.csv" in capsys.readouterr().out
    assert not list(shifted.records.rglob("rating-movers.csv"))
    assert {path.name for path in folder.iterdir()} == {
        "run.json",
        "report",
        "break-totals.json",
    }
    left = [path for path in folder.rglob("*") if path.is_file()]
    assert not any(names_a_player(path.read_text()) for path in left)


# Candidates that fail.


@pytest.fixture
def code_place(lock_template: Place, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ScorePlace:
    """A cycle with code in this repository, which still gives good ratings at the lock."""
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:60])
    register(monkeypatch)
    candidate = in_repository(lock_template, setting={"start": 3.6})
    return build_scoring(lock_template, tmp_path / "code", plan("parameter-set", candidate))


def fail(*given: Any) -> Any:
    raise ValueError(f"no rating for {player(1)}")


@pytest.mark.parametrize(
    "ratings",
    [
        fail,
        lambda *given: code_ratings(*given) | {"doubles": {player(99): 3.5}},
        lambda *given: code_ratings(*given) | {"doubles": {player(1): float("nan")}},
        lambda *given: code_ratings(*given) | {"doubles": {player(1): player(2)}},
        lambda *given: player(1),
    ],
)
def test_code_that_fails_shows_no_player(
    ratings: Any,
    code_place: ScorePlace,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    register(monkeypatch, ratings)
    assert score_command(code_place) == 0
    capsys.readouterr()
    assert score_command(code_place, *ANSWER) == 2
    shown = capsys.readouterr()
    assert shown.err.startswith("open-eval: ")
    assert not names_a_player(f"{shown.out}{shown.err}")
    [failure] = code_place.records.rglob("failure.txt")
    assert failure.read_text() == "PredictionError"
    assert "refs/tags/cycle-01-score" not in code_place.remote()


def test_code_without_ratings_gets_no_locked_run(
    code_place: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = IN_REPOSITORY["test"]
    less = type(entry)(entry.predict, entry.no_change, entry.changes_parameter)
    monkeypatch.setitem(IN_REPOSITORY, "test", less)
    with pytest.raises(ScoreError, match="cannot make these parts .*: the rating-shift summary"):
        code_place.score()
    [run] = code_place.runs().values()
    assert (run.kind, run.refusal) == ("refused", "missing-parts")
    # A deviation on newer code says that the part is missing, and shows no zero in its place.
    (code_place.repo / "METHOD.md").write_text("Another method.\n")
    git(code_place.repo, "commit", "-qam", "Change the method")
    scored = code_place.score(deviation="Newer code.")
    text = code_place.report(scored.commit, folder="cycles/01/deviation-1")
    assert "**This report is not complete.**" in text
    assert "the rating-shift summary." in text
    assert "## Rating shifts" not in text


def test_an_engine_that_fails_on_the_ratings_shows_no_player(
    lock_template: Place, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Its predictions are fine, and only the replay for the ratings fails.
    edit = f"""
import builtins
def _replay(*given, **more):
    raise ValueError("no rating for {player(1)}")
_import = builtins.__import__
def _patched(name, *given, **more):
    found = _import(name, *given, **more)
    if name == "open_evaluation.predict" and hasattr(found, "replay"):
        found.replay = _replay
    return found
builtins.__import__ = _patched
"""
    wheel = make_wheel(tmp_path / "engine.whl", edit=edit)
    release = read_release(lock_template.repo / "release.json")
    candidate = asdict(engine_candidate(wheel, built_on=release))
    place = build_scoring(
        lock_template, tmp_path / "cycle", plan("feature", candidate, "It is faster."), wheel
    )
    given = ("--candidate-wheel", str(wheel))
    assert score_command(place, *given, index=lambda version: None) == 0
    capsys.readouterr()
    assert score_command(place, *given, *ANSWER, index=lambda version: None) == 2
    shown = capsys.readouterr()
    assert "the candidate's engine failed: ValueError: no rating for (code)" in shown.err
    assert not names_a_player(f"{shown.out}{shown.err}")
