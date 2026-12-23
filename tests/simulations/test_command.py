# SPDX-License-Identifier: AGPL-3.0-or-later
import shutil
from pathlib import Path

import pytest
from small import SMALL_SIZES

from open_evaluation.cli import main
from open_evaluation.simulations import command

REPORTS = Path(__file__).parents[2] / "reports" / "behavior-2026-11"


@pytest.fixture(autouse=True)
def small_sizes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(command, "SIZES", SMALL_SIZES)


@pytest.fixture
def never_simulated(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object) -> None:
        raise AssertionError("the simulation started")

    monkeypatch.setattr(command, "run", refuse)


@pytest.fixture(scope="module")
def first_run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The files of one run with one job. Tests that change them work on a copy."""
    out = tmp_path_factory.mktemp("simulate") / "new" / "folder"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(command, "SIZES", SMALL_SIZES)
        assert main(["simulate", "--out", str(out), "--replicates", "2", "--jobs", "1"]) == 0
    return out


def contents(folder: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in folder.iterdir()}


def test_the_files_are_the_published_ones_without_the_real_data(first_run: Path) -> None:
    published = {path.name for path in REPORTS.iterdir() if not path.name.startswith("real-")}
    assert contents(first_run).keys() == published


def test_two_jobs_write_the_same_files(
    first_run: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "again"
    options = ["--replicates", "2", "--jobs", "2", "--compare", str(first_run)]
    assert main(["simulate", "--out", str(out), *options]) == 0
    assert contents(out) == contents(first_run)
    printed = capsys.readouterr().out
    assert "one unit apart in the last printed place: 0" in printed
    assert "differences: 0" in printed
    assert "not compared:" in printed


def test_a_changed_number_exits_1_and_is_named(
    first_run: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    published = tmp_path / "published"
    shutil.copytree(first_run, published)
    lines = (published / "farming.csv").read_text().splitlines()
    lines[1] = "v1,mean,farming,1,9.000000,9.000000,9.000000"
    (published / "farming.csv").write_text("\n".join(lines) + "\n")
    options = ["--replicates", "2", "--jobs", "1", "--compare", str(published)]
    assert main(["simulate", "--out", str(tmp_path / "out"), *options]) == 1
    printed = capsys.readouterr().out
    assert "differs: farming.csv, line 2:" in printed
    assert "differences: 1" in printed
    # The files are kept, because they show the difference.
    assert contents(tmp_path / "out") == contents(first_run)


def test_a_long_list_of_differences_is_cut(
    first_run: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    options = ["--seed", "1", "--replicates", "2", "--jobs", "1", "--compare", str(first_run)]
    assert main(["simulate", "--out", str(tmp_path / "out"), *options]) == 1
    printed = capsys.readouterr().out.splitlines()
    assert sum(line.startswith("differs: ") for line in printed) == 20
    assert any(line.endswith("more differences") for line in printed)


@pytest.mark.usefixtures("never_simulated")
@pytest.mark.parametrize("option", ["--replicates", "--jobs"])
@pytest.mark.parametrize("value", ["0", "-1", "two"])
def test_a_count_below_1_is_refused(
    option: str, value: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["simulate", "--out", str(tmp_path), option, value])
    assert stop.value.code == 2
    assert "must be a whole number of at least 1" in capsys.readouterr().err


@pytest.mark.usefixtures("never_simulated")
def test_a_folder_that_is_not_empty_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "mine.txt").write_text("keep")
    assert main(["simulate", "--out", str(tmp_path)]) == 2
    assert "is not empty" in capsys.readouterr().err
    assert contents(tmp_path) == {"mine.txt": b"keep"}


@pytest.mark.usefixtures("never_simulated")
def test_a_file_in_place_of_the_folder_is_refused(tmp_path: Path) -> None:
    (tmp_path / "file").write_text("keep")
    assert main(["simulate", "--out", str(tmp_path / "file")]) == 2


@pytest.mark.usefixtures("never_simulated")
def test_the_published_folder_is_read_before_the_simulation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    assert main(["simulate", "--out", str(out), "--compare", str(tmp_path / "absent")]) == 2
    assert "is not a folder" in capsys.readouterr().err
    assert not out.exists()
