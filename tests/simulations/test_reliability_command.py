# SPDX-License-Identifier: AGPL-3.0-or-later
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from small_reliability import (
    FEW_OTHERS,
    FEW_SCENARIOS,
    SMALL_SEED,
    SMALL_SIZES,
    small_reliability,
)

from open_evaluation.cli import main
from open_evaluation.simulations import reliability_study
from open_evaluation.simulations.reliability_report import (
    CSV_NAMES,
    ERROR_FIGURE,
    REPORT_NAME,
    STATED_FIGURE,
)

STUDY = ["study", "--name", "reliability"]


@pytest.fixture(scope="module", autouse=True)
def small_sizes() -> Iterator[None]:
    """No test here runs the study with its own seed."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(reliability_study, "SEED", SMALL_SEED)
        patch.setattr(reliability_study, "SIZES", SMALL_SIZES)
        patch.setattr(reliability_study, "SCENARIOS", FEW_SCENARIOS)
        patch.setattr(reliability_study, "OTHER_ASSUMPTIONS", FEW_OTHERS)
        yield


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[object, ...]]:
    """The arguments of every run, which gives the results that the tests share."""
    found = []

    def run(*args: object) -> reliability_study.ReliabilityResults:
        found.append(args)
        return small_reliability()

    monkeypatch.setattr(reliability_study, "run_reliability", run)
    return found


def contents(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_the_command_runs_the_constants_and_writes_every_file(
    calls: list[tuple[object, ...]], tmp_path: Path
) -> None:
    out = tmp_path / "new" / "folder"
    assert main([*STUDY, "--out", str(out), "--jobs", "3"]) == 0
    assert calls == [(SMALL_SEED, SMALL_SIZES, 3)]
    assert contents(out).keys() == {REPORT_NAME, *CSV_NAMES, ERROR_FIGURE, STATED_FIGURE}


def test_two_jobs_write_the_same_files_and_a_change_is_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    first, second, third = (tmp_path / name for name in ("first", "second", "third"))
    with monkeypatch.context() as patch:
        patch.setattr(reliability_study, "run_reliability", lambda *args: small_reliability())
        assert main([*STUDY, "--out", str(first), "--jobs", "1"]) == 0
    assert main([*STUDY, "--out", str(second), "--jobs", "2", "--compare", str(first)]) == 0
    assert contents(first) == contents(second)
    printed = capsys.readouterr().out
    assert "differences: 0" in printed
    assert "not compared: the figures" in printed
    # A change in any text file is named.
    names = (REPORT_NAME, *CSV_NAMES)
    for name in names:
        text = (first / name).read_text()
        (first / name).write_text("9" + text)
    monkeypatch.setattr(reliability_study, "run_reliability", lambda *args: small_reliability())
    assert main([*STUDY, "--out", str(third), "--compare", str(first)]) == 1
    printed = capsys.readouterr().out
    assert all(f"differs: {name}, line 1:" in printed for name in names)
    assert f"differences: {len(names)}" in printed


def test_nothing_runs_without_an_empty_folder_and_the_published_files(
    calls: list[tuple[object, ...]], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "mine.txt").write_text("keep")
    assert main([*STUDY, "--out", str(tmp_path)]) == 2
    assert "is not empty" in capsys.readouterr().err
    published = tmp_path / "published"
    published.mkdir()
    for name in CSV_NAMES:
        (published / name).write_text("")
    out = tmp_path / "out"
    assert main([*STUDY, "--out", str(out), "--compare", str(published)]) == 2
    assert f"has no {REPORT_NAME}" in capsys.readouterr().err
    assert not out.exists() and calls == []


def test_an_unknown_name_shows_both_studies(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["study", "--name", "other", "--out", str(tmp_path / "out")])
    assert stop.value.code == 2
    error = capsys.readouterr().err
    assert "self-reported" in error and "reliability" in error


def test_a_study_never_takes_the_place_of_the_other(
    calls: list[tuple[object, ...]], tmp_path: Path
) -> None:
    published = tmp_path / "published"
    shutil.copytree(Path(__file__).parents[2] / "reports" / "self-reported-2026-12", published)
    assert main([*STUDY, "--out", str(tmp_path / "out"), "--compare", str(published)]) == 2
    assert calls == []
