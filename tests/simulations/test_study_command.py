# SPDX-License-Identifier: AGPL-3.0-or-later
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from small_study import FEW_WORLDS, SMALL_SEED, SMALL_SIZES, small_study

from open_evaluation.cli import main
from open_evaluation.simulations import self_reported, study_command
from open_evaluation.simulations.self_reported import SelfReportedResults
from open_evaluation.simulations.study_report import CSV_NAMES, REPORT_NAME
from open_evaluation.terms import HASH_LIST, term_hash

STUDY = ["study", "--name", "self-reported"]


@pytest.fixture(scope="module", autouse=True)
def small_sizes() -> Iterator[None]:
    """No test here runs the study with its own seed."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(study_command, "SEED", SMALL_SEED)
        patch.setattr(study_command, "SIZES", SMALL_SIZES)
        patch.setattr(self_reported, "PARTS", FEW_WORLDS)
        yield


@pytest.fixture
def never_run(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object) -> None:
        raise AssertionError("the study started")

    monkeypatch.setattr(study_command, "run_self_reported", refuse)


@pytest.fixture
def already_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(study_command, "run_self_reported", lambda *args: small_study())


@pytest.fixture(scope="module")
def first_run(tmp_path_factory: pytest.TempPathFactory, small_sizes: None) -> Path:
    """The files of one run with one job. Tests that change them work on a copy.

    The run itself is the one that the other tests of the study share.
    """
    out = tmp_path_factory.mktemp("study") / "new" / "folder"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(study_command, "run_self_reported", lambda *args: small_study())
        assert main([*STUDY, "--out", str(out), "--jobs", "1"]) == 0
    return out


def contents(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_the_study_runs_with_the_constants_and_the_jobs_asked_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def run(*args: object) -> SelfReportedResults:
        calls.append(args)
        return small_study()

    monkeypatch.setattr(study_command, "run_self_reported", run)
    assert main([*STUDY, "--out", str(tmp_path / "out"), "--jobs", "3"]) == 0
    assert calls == [(study_command.SEED, study_command.SIZES, 3)]


def test_the_command_writes_the_report_the_tables_and_the_figures(first_run: Path) -> None:
    figures = {
        "weights-v1.png",
        "weights-defaults.png",
        "repeats-inside.png",
        "repeats-outsiders.png",
    }
    assert contents(first_run).keys() == {REPORT_NAME, *CSV_NAMES} | figures


def test_two_jobs_write_the_same_files(
    first_run: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "again"
    assert main([*STUDY, "--out", str(out), "--jobs", "2", "--compare", str(first_run)]) == 0
    assert contents(out) == contents(first_run)
    printed = capsys.readouterr().out
    assert "differences: 0" in printed
    assert "not compared: the figures" in printed
    (numbers,) = (x for x in printed.splitlines() if x.startswith("numbers compared with"))
    assert int(numbers.rsplit(": ", 1)[1]) > 5000


@pytest.mark.usefixtures("already_run")
def test_a_change_in_the_first_line_of_every_text_file_is_found(
    first_run: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    published = tmp_path / "published"
    shutil.copytree(first_run, published)
    names = (REPORT_NAME, *CSV_NAMES)
    for name in names:
        text = (published / name).read_text()
        (published / name).write_text("9" + text)
    out = tmp_path / "out"
    assert main([*STUDY, "--out", str(out), "--compare", str(published)]) == 1
    printed = capsys.readouterr().out
    assert all(f"differs: {name}, line 1:" in printed for name in names)
    assert "differences: 8" in printed
    # The files are kept, because they show the difference.
    assert contents(out) == contents(first_run)


@pytest.mark.usefixtures("never_run")
def test_an_unknown_name_is_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["study", "--name", "other", "--out", str(tmp_path / "out")])
    assert stop.value.code == 2
    assert "self-reported" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


@pytest.mark.usefixtures("never_run")
@pytest.mark.parametrize("missing", ["--name", "--out"])
def test_the_name_and_the_folder_are_required(missing: str, tmp_path: Path) -> None:
    options = {"--name": "self-reported", "--out": str(tmp_path / "out")}
    del options[missing]
    with pytest.raises(SystemExit) as stop:
        main(["study", *(text for option in options.items() for text in option)])
    assert stop.value.code == 2


@pytest.mark.usefixtures("never_run")
def test_a_folder_that_is_not_empty_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "mine.txt").write_text("keep")
    assert main([*STUDY, "--out", str(tmp_path)]) == 2
    assert "is not empty" in capsys.readouterr().err
    assert contents(tmp_path) == {"mine.txt": b"keep"}


@pytest.mark.usefixtures("never_run")
def test_the_published_files_are_read_before_the_study(
    first_run: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    published = tmp_path / "published"
    shutil.copytree(first_run, published)
    (published / "noise.csv").unlink()
    out = tmp_path / "out"
    assert main([*STUDY, "--out", str(out), "--compare", str(published)]) == 2
    assert "has no noise.csv" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.usefixtures("never_run")
def test_outside_a_checkout_there_is_no_hash_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main([*STUDY, "--out", str(tmp_path / "out")]) == 2
    error = capsys.readouterr().err
    assert "Run this in the checkout." in error
    # The command has no such option.
    assert "--hashes" not in error


@pytest.mark.usefixtures("already_run")
def test_a_forbidden_term_leaves_the_folder_empty(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / HASH_LIST).parent.mkdir()
    (repo / HASH_LIST).write_text(term_hash("simulated leagues") + "\n")
    monkeypatch.chdir(repo)
    out = tmp_path / "out"
    assert main([*STUDY, "--out", str(out)]) == 1
    assert REPORT_NAME in capsys.readouterr().err
    assert list(out.iterdir()) == []
