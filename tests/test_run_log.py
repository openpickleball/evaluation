# SPDX-License-Identifier: AGPL-3.0-or-later
"""The private log of the score runs, which shows every look at a cycle's result."""

import os
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from conftest import git
from open_evaluation.paths import PrivatePathError
from open_evaluation.records import ExistingRecordError, Records, RecordsError, open_records


@pytest.fixture
def records(tmp_path: Path) -> Records:
    (tmp_path / "data").mkdir()
    return open_records(tmp_path / "records", tmp_path / "data")


def files_in(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_the_runs_of_a_cycle_are_numbered_from_one(records: Records) -> None:
    assert records.runs(1) == {}
    assert [records.add_run(1, b"first"), records.add_run(1, b"second")] == [1, 2]
    assert records.add_run(2, b"other cycle") == 1
    assert records.runs(1) == {1: b"first", 2: b"second"}
    assert files_in(records.root) == {
        "scores/cycle-01/run-1/run.json": b"first",
        "scores/cycle-01/run-2/run.json": b"second",
        "scores/cycle-02/run-1/run.json": b"other cycle",
    }


def test_the_tenth_run_comes_after_the_ninth(records: Records) -> None:
    for number in range(1, 12):
        assert records.add_run(1, str(number).encode()) == number
    assert list(records.runs(1)) == list(range(1, 12))


def test_a_run_folder_without_a_finished_record_is_no_run(records: Records) -> None:
    records.add_run(1, b"first")
    cycle = records.root / "scores/cycle-01"
    (cycle / "run-2").mkdir()
    (cycle / "run-2/.new-abc").write_bytes(b"half")
    (cycle / "run-03").mkdir()
    (cycle / "run-03/run.json").write_bytes(b"no name of a run")
    assert records.runs(1) == {1: b"first"}
    assert records.add_run(1, b"second") == 2


def test_a_missing_run_is_never_filled_in(records: Records) -> None:
    for record in (b"first", b"second", b"third"):
        records.add_run(1, record)
    (records.root / "scores/cycle-01/run-2/run.json").unlink()
    assert records.add_run(1, b"fourth") == 4


def test_a_record_that_is_a_broken_link_is_an_error(records: Records) -> None:
    records.add_run(1, b"first")
    record = records.root / "scores/cycle-01/run-1/run.json"
    record.unlink()
    record.symlink_to(record.parent / "gone")
    with pytest.raises(FileNotFoundError):
        records.runs(1)


def test_a_run_that_another_process_just_logged_is_not_replaced(
    records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    records.add_run(1, b"first")
    with monkeypatch.context() as patch:
        # The other process logged its run after this one looked.
        patch.setattr(Records, "runs", lambda self, cycle: {})
        with pytest.raises(ExistingRecordError, match="Run score again"):
            records.add_run(1, b"second")
    assert records.runs(1) == {1: b"first"}


def test_runs_at_the_same_time_never_share_a_number(records: Records) -> None:
    together = Barrier(8)

    def add(name: int) -> tuple[int, bytes] | None:
        record = str(name).encode()
        together.wait()
        try:
            return records.add_run(1, record), record
        except ExistingRecordError:
            return None

    with ThreadPoolExecutor(8) as pool:
        added = [one for one in pool.map(add, range(8)) if one is not None]
    assert added
    assert sorted(added) == list(records.runs(1).items())


def test_a_run_keeps_its_files_beside_its_record(records: Records) -> None:
    run = records.add_run(1, b"first")
    records.write_run_file(1, run, "predictions.csv", b"private")
    records.write_run_file(1, run, "report/report.md", b"public")
    assert records.run_file(1, run, "predictions.csv") == b"private"
    assert records.run_file(1, run, "report/report.md") == b"public"
    assert records.run_folder(1, run) == records.root / "scores/cycle-01/run-1"
    assert files_in(records.run_folder(1, run)).keys() == {
        "run.json",
        "predictions.csv",
        "report/report.md",
    }


def test_a_run_file_is_never_replaced(records: Records) -> None:
    run = records.add_run(1, b"first")
    records.write_run_file(1, run, "predictions.csv", b"private")
    for name in ("predictions.csv", "run.json"):
        with pytest.raises(ExistingRecordError):
            records.write_run_file(1, run, name, b"other")
    assert records.run_file(1, run, "predictions.csv") == b"private"
    assert records.runs(1) == {1: b"first"}


def test_a_missing_run_file_is_refused(records: Records) -> None:
    run = records.add_run(1, b"first")
    with pytest.raises(RecordsError, match=r"run 1 of cycle 1 has no predictions\.csv"):
        records.run_file(1, run, "predictions.csv")


def test_a_run_that_is_not_logged_gets_no_file(records: Records) -> None:
    with pytest.raises(RecordsError, match="no record of run 1 of cycle 1"):
        records.write_run_file(1, 1, "predictions.csv", b"private")
    assert not records.root.exists()


@pytest.mark.parametrize("name", ["", ".", "..", "../run.json", "a/../../b", "/tmp/a"])
def test_a_run_file_stays_in_its_run_folder(name: str, records: Records) -> None:
    run = records.add_run(1, b"first")
    with pytest.raises(RecordsError, match="must be a path inside the run folder"):
        records.write_run_file(1, run, name, b"private")
    with pytest.raises(RecordsError, match="must be a path inside the run folder"):
        records.run_file(1, run, name)
    assert files_in(records.root) == {"scores/cycle-01/run-1/run.json": b"first"}


@pytest.mark.parametrize("name", ["scores", "scores/cycle-01", "scores/cycle-01/run-1"])
def test_no_run_is_written_through_a_link_into_a_checkout(
    name: str, records: Records, repo: Path
) -> None:
    (records.root / name).parent.mkdir(parents=True)
    (records.root / name).symlink_to(repo)
    with pytest.raises(PrivatePathError):
        records.add_run(1, b"first")
    assert git(repo, "status", "--porcelain") == ""
    assert [path.name for path in repo.iterdir()] == [".git"]


def test_no_run_file_is_written_through_a_link(records: Records, repo: Path) -> None:
    run = records.add_run(1, b"first")
    folder = records.run_folder(1, run)
    (folder / "report").symlink_to(repo)
    with pytest.raises(PrivatePathError):
        records.write_run_file(1, run, "report/report.md", b"private")
    (folder / "export").symlink_to(records.data)
    with pytest.raises(RecordsError, match="separate folders"):
        records.write_run_file(1, run, "export/report.md", b"private")
    assert [path.name for path in repo.iterdir()] == [".git"]
    assert list(records.data.iterdir()) == []


def test_the_folder_of_a_run_is_checked(records: Records, repo: Path) -> None:
    (records.root / "scores/cycle-01").mkdir(parents=True)
    (records.root / "scores/cycle-01/run-1").symlink_to(repo)
    with pytest.raises(PrivatePathError):
        records.run_folder(1, 1)


def test_the_run_log_is_private_to_its_owner(records: Records) -> None:
    before = os.umask(0)
    try:
        run = records.add_run(1, b"first")
        records.write_run_file(1, run, "report/report.md", b"public")
    finally:
        os.umask(before)
    for path in (records.root, *records.root.rglob("*")):
        assert stat.S_IMODE(path.stat().st_mode) == (0o700 if path.is_dir() else 0o600), path


def test_the_history_of_a_lock_is_read_back(records: Records) -> None:
    with pytest.raises(RecordsError, match="no history of cycle 1"):
        records.history(1)
    records.write_pending(1, "a" * 40, b"lock", b"history")
    with pytest.raises(RecordsError, match="no history of cycle 1"):
        records.history(1)
    records.finish(1, "a" * 40)
    assert records.history(1) == b"history"


def test_a_run_gets_the_number_that_its_record_was_made_for_or_none(records: Records) -> None:
    assert records.add_run(1, b"first", expected=1) == 1
    for expected in (1, 3):
        with pytest.raises(ExistingRecordError, match="Run score again"):
            records.add_run(1, b"second", expected=expected)
    assert records.runs(1) == {1: b"first"}
