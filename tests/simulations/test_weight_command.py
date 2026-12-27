# SPDX-License-Identifier: AGPL-3.0-or-later
"""The study of the team weight through the command."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from small_team_weight import (
    FEW_WEIGHTS,
    FEW_WORLDS,
    SMALL_SEED,
    SMALL_SIZES,
    small_team_weight,
)

from open_evaluation.cli import main
from open_evaluation.simulations import weight_study
from open_evaluation.simulations.weight_report import (
    CSV_NAMES,
    FIGURE,
    REPORT_NAME,
    csv_files,
    markdown,
)

STUDY = ["study", "--name", "team-weight"]


@pytest.fixture(scope="module", autouse=True)
def small_sizes() -> Iterator[None]:
    """No test here runs the study with its own seed."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(weight_study, "SEED", SMALL_SEED)
        patch.setattr(weight_study, "SIZES", SMALL_SIZES)
        yield


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[object, ...]]:
    """The arguments of every run, which gives the results that the tests share."""
    found = []

    def run(*args: object) -> weight_study.WeightResults:
        found.append(args)
        return small_team_weight()

    monkeypatch.setattr(weight_study, "run_team_weight", run)
    return found


def contents(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_the_command_runs_the_constants_and_writes_every_file(
    calls: list[tuple[object, ...]], tmp_path: Path
) -> None:
    out = tmp_path / "new" / "folder"
    assert main([*STUDY, "--out", str(out), "--jobs", "3"]) == 0
    assert calls == [(SMALL_SEED, SMALL_SIZES, 3)]
    assert contents(out).keys() == {REPORT_NAME, *CSV_NAMES, FIGURE}


def test_the_worlds_and_weights_of_a_run_are_those_of_the_study() -> None:
    worlds, weights = weight_study.run_team_weight.__defaults__
    assert worlds is weight_study.WORLDS and weights is weight_study.TRUE_WEIGHTS


def test_a_rerun_has_no_difference_and_a_change_is_found(
    calls: list[tuple[object, ...]], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second, third = (tmp_path / name for name in ("first", "second", "third"))
    assert main([*STUDY, "--out", str(first)]) == 0
    assert main([*STUDY, "--out", str(second), "--compare", str(first)]) == 0
    assert "differences: 0" in capsys.readouterr().out
    names = (REPORT_NAME, *CSV_NAMES)
    for name in names:
        text = (first / name).read_text()
        (first / name).write_text("9" + text)
    assert main([*STUDY, "--out", str(third), "--compare", str(first)]) == 1
    printed = capsys.readouterr().out
    assert all(f"differs: {name}, line 1:" in printed for name in names)
    assert f"differences: {len(names)}" in printed


RUN = """
import sys
from small_team_weight import *
from open_evaluation.simulations.weight_report import csv_files, markdown
if __name__ == "__main__":
    found = run_team_weight(SMALL_SEED, SMALL_SIZES, 2, FEW_WORLDS, FEW_WEIGHTS)
    sys.stdout.write("".join([markdown(found), *csv_files(found).values()]))
"""


def test_neither_the_jobs_nor_the_hash_seed_change_a_byte(tmp_path: Path) -> None:
    script = tmp_path / "run.py"
    script.write_text(RUN)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path), "PYTHONHASHSEED": "123"}
    run = subprocess.run([sys.executable, script], env=env, capture_output=True, check=True)
    results = small_team_weight()
    here = "".join([markdown(results), *csv_files(results).values()])
    assert run.stdout.decode() == here
    assert len(results.looks) == len(FEW_WORLDS) * len(FEW_WEIGHTS) * 4


def test_nothing_runs_without_an_empty_folder(
    calls: list[tuple[object, ...]], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "mine.txt").write_text("keep")
    assert main([*STUDY, "--out", str(tmp_path)]) == 2
    assert "is not empty" in capsys.readouterr().err
    assert calls == []


def test_an_unknown_name_shows_all_four_studies(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["study", "--name", "other", "--out", str(tmp_path / "out")])
    assert stop.value.code == 2
    error = capsys.readouterr().err
    names = ("self-reported", "reliability", "win-weight-and-bridges", STUDY[-1])
    assert all(name in error for name in names)
