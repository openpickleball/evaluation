# SPDX-License-Identifier: AGPL-3.0-or-later
from collections.abc import Iterator
from pathlib import Path

import pytest
from small_win_weight import FEW_PARTS, SMALL_SEED, SMALL_SIZES, small_win_weight

from open_evaluation.cli import main
from open_evaluation.simulations import win_weight_study
from open_evaluation.simulations.win_weight_report import (
    CSV_NAMES,
    GAP_FIGURE,
    REPORT_NAME,
    THROW_FIGURE,
)

STUDY = ["study", "--name", "win-weight-and-bridges"]


@pytest.fixture(scope="module", autouse=True)
def small_sizes() -> Iterator[None]:
    """No test here runs the study with its own seed."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(win_weight_study, "SEED", SMALL_SEED)
        patch.setattr(win_weight_study, "SIZES", SMALL_SIZES)
        patch.setattr(win_weight_study, "PARTS", FEW_PARTS)
        yield


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[object, ...]]:
    """The arguments of every run, which gives the results that the tests share."""
    found = []

    def run(*args: object) -> win_weight_study.WinWeightResults:
        found.append(args)
        return small_win_weight()

    monkeypatch.setattr(win_weight_study, "run_win_weight", run)
    return found


def contents(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_the_command_runs_the_constants_and_writes_every_file(
    calls: list[tuple[object, ...]], tmp_path: Path
) -> None:
    out = tmp_path / "new" / "folder"
    assert main([*STUDY, "--out", str(out), "--jobs", "3"]) == 0
    assert calls == [(SMALL_SEED, SMALL_SIZES, 3)]
    assert contents(out).keys() == {REPORT_NAME, *CSV_NAMES, THROW_FIGURE, GAP_FIGURE}


def test_two_jobs_write_the_same_files_and_a_change_is_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second, third = (tmp_path / name for name in ("first", "second", "third"))
    with monkeypatch.context() as patch:
        patch.setattr(win_weight_study, "run_win_weight", lambda *args: small_win_weight())
        assert main([*STUDY, "--out", str(first), "--jobs", "1"]) == 0
    assert main([*STUDY, "--out", str(second), "--jobs", "2", "--compare", str(first)]) == 0
    assert contents(first) == contents(second)
    printed = capsys.readouterr().out
    assert "differences: 0" in printed
    names = (REPORT_NAME, *CSV_NAMES)
    for name in names:
        text = (first / name).read_text()
        (first / name).write_text("9" + text)
    monkeypatch.setattr(win_weight_study, "run_win_weight", lambda *args: small_win_weight())
    assert main([*STUDY, "--out", str(third), "--compare", str(first)]) == 1
    printed = capsys.readouterr().out
    assert all(f"differs: {name}, line 1:" in printed for name in names)
    assert f"differences: {len(names)}" in printed


def test_nothing_runs_without_an_empty_folder(
    calls: list[tuple[object, ...]], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "mine.txt").write_text("keep")
    assert main([*STUDY, "--out", str(tmp_path)]) == 2
    assert "is not empty" in capsys.readouterr().err
    assert calls == []


def test_an_unknown_name_shows_all_three_studies(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["study", "--name", "other", "--out", str(tmp_path / "out")])
    assert stop.value.code == 2
    error = capsys.readouterr().err
    assert all(name in error for name in ("self-reported", "reliability", STUDY[-1]))
