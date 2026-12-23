# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import os
import stat
from datetime import date
from pathlib import Path

import pytest

from conftest import csv_bytes, match_row, withheld_row
from open_evaluation.paths import PrivatePathError
from open_evaluation.records import (
    ExistingRecordError,
    Export,
    Records,
    RecordsError,
    open_records,
    read_export,
)

MATCHES = csv_bytes(match_row(1))
WITHHELD = csv_bytes(withheld_row(11, 11))
EXPORT = Export(MATCHES, WITHHELD)
COMMIT, OTHER = "a" * 40, "b" * 40
MONDAY = date(2027, 3, 15)


@pytest.fixture
def data(tmp_path: Path) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "matches.csv").write_bytes(MATCHES)
    (folder / "withheld.csv").write_bytes(WITHHELD)
    return folder


@pytest.fixture
def records(tmp_path: Path, data: Path) -> Records:
    return open_records(tmp_path / "records", data)


def files_in(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_an_export_is_read_with_its_versions(data: Path) -> None:
    export = read_export(data)
    assert export == EXPORT
    assert export.matches_sha256 == hashlib.sha256(MATCHES).hexdigest()
    assert export.data_version == export.matches_sha256[:12]
    assert export.withheld_sha256 == hashlib.sha256(WITHHELD).hexdigest()


def test_an_export_can_lack_its_second_file(data: Path) -> None:
    (data / "withheld.csv").unlink()
    export = read_export(data)
    assert (export.withheld, export.withheld_sha256) == (None, None)
    (data / "withheld.csv").symlink_to(data / "gone")
    with pytest.raises(FileNotFoundError):
        read_export(data)


def test_an_export_inside_a_checkout_is_refused(repo: Path) -> None:
    (repo / "matches.csv").write_bytes(MATCHES)
    with pytest.raises(PrivatePathError):
        read_export(repo)


def test_an_export_is_kept_once_under_its_version(records: Records) -> None:
    records.keep_export(EXPORT)
    records.keep_export(EXPORT)
    version = EXPORT.data_version
    assert files_in(records.root) == {
        f"exports/{version}/matches.csv": MATCHES,
        f"exports/{version}/withheld-{EXPORT.withheld_sha256[:12]}.csv": WITHHELD,
    }


def test_the_same_matches_can_come_with_other_withheld_ones(records: Records) -> None:
    # A quiet week changes no counted match, but a dispute can still open or end.
    other = csv_bytes(withheld_row(12, 12))
    records.keep_export(EXPORT)
    records.keep_export(Export(MATCHES, other))
    records.keep_export(Export(MATCHES, None))
    assert sorted(files_in(records.root).values()) == sorted([MATCHES, WITHHELD, other])


def test_another_file_with_the_same_version_stops(records: Records) -> None:
    folder = records.root / "exports" / EXPORT.data_version
    folder.mkdir(parents=True)
    (folder / "matches.csv").write_bytes(b"other")
    with pytest.raises(RecordsError, match="another file"):
        records.keep_export(EXPORT)
    assert (folder / "matches.csv").read_bytes() == b"other"


def test_everything_is_private_to_its_owner(records: Records) -> None:
    before = os.umask(0)
    try:
        records.keep_export(EXPORT)
        records.write_count(1, MONDAY, b"{}")
        records.write_pending(1, COMMIT, b"{}", b"history")
    finally:
        os.umask(before)
    for path in (records.root, *records.root.rglob("*")):
        assert stat.S_IMODE(path.stat().st_mode) == (0o700 if path.is_dir() else 0o600), path


def test_a_count_is_never_replaced(records: Records) -> None:
    records.write_count(1, MONDAY, b"first")
    with pytest.raises(ExistingRecordError, match="2027-03-15"):
        records.write_count(1, MONDAY, b"second")
    records.write_count(2, date(2027, 3, 8), b"other cycle")
    records.write_count(1, date(2027, 3, 8), b"earlier")
    assert records.counts(1) == [b"earlier", b"first"]
    assert records.counts(3) == []


def test_a_file_that_was_not_finished_is_no_record(records: Records) -> None:
    records.write_count(1, MONDAY, b"first")
    (records.root / "counts/cycle-01/.new-abc").write_bytes(b"half")
    assert records.counts(1) == [b"first"]


def test_an_unfinished_lock_becomes_the_lock(records: Records) -> None:
    assert records.locked_cycles() == []
    records.write_pending(1, COMMIT, b"lock", b"history")
    assert records.locked_cycles() == []
    assert records.pending(1) == [COMMIT]
    assert records.pending(2) == []
    assert records.pending_lock(1, COMMIT) == b"lock"
    records.finish(1, COMMIT)
    assert records.locked_cycles() == [1]
    assert records.pending(1) == []
    assert records.lock(1) == b"lock"
    assert files_in(records.root) == {
        "locks/cycle-01/lock.json": b"lock",
        "locks/cycle-01/history.csv": b"history",
    }


def test_finishing_never_replaces_a_lock(records: Records) -> None:
    records.write_pending(1, COMMIT, b"lock", b"history")
    records.finish(1, COMMIT)
    records.write_pending(1, OTHER, b"other", b"other")
    with pytest.raises(ExistingRecordError):
        records.finish(1, OTHER)
    assert records.lock(1) == b"lock"


def test_an_unfinished_lock_can_be_dropped(records: Records) -> None:
    records.write_pending(12, COMMIT, b"lock", b"history")
    records.write_pending(12, OTHER, b"lock", b"history")
    records.drop_pending(12, COMMIT)
    records.drop_pending(12, COMMIT)
    assert records.pending(12) == [OTHER]


def test_a_missing_lock_is_refused(records: Records) -> None:
    with pytest.raises(RecordsError, match="no lock record of cycle 1"):
        records.lock(1)


def test_records_inside_a_checkout_are_refused(repo: Path, data: Path) -> None:
    with pytest.raises(PrivatePathError):
        open_records(repo / "records", data)


@pytest.mark.parametrize("name", ["data", "data/records", "."])
def test_the_records_and_the_export_are_apart(name: str, data: Path) -> None:
    with pytest.raises(RecordsError, match="separate"):
        open_records(data.parent / name, data)


def test_a_lock_that_another_run_finished_can_be_finished_again(records: Records) -> None:
    records.write_pending(1, COMMIT, b"lock", b"history")
    records.finish(1, COMMIT)
    records.write_pending(1, COMMIT, b"lock", b"history")
    records.finish(1, COMMIT)
    assert (records.lock(1), records.pending(1)) == (b"lock", [])
