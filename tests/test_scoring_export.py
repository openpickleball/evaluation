# SPDX-License-Identifier: AGPL-3.0-or-later
"""The export that a cycle is scored on has a third file, which no other command needs."""

import hashlib
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import csv_bytes, match_row, withheld_row
from lock_repo import FIRST_LOCK, FakeClock, Place, at
from open_evaluation.count import run_count
from open_evaluation.paths import PrivatePathError
from open_evaluation.records import (
    Export,
    Records,
    RecordsError,
    open_records,
    read_export,
    read_scoring_export,
)

MATCHES = csv_bytes(match_row(1))
WITHHELD = csv_bytes(withheld_row(11, 11))
COUNTS = b"counts"
EXPORT = Export(MATCHES, WITHHELD, COUNTS)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def data(tmp_path: Path) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "matches.csv").write_bytes(MATCHES)
    (folder / "withheld.csv").write_bytes(WITHHELD)
    (folder / "window_counts.json").write_bytes(COUNTS)
    return folder


@pytest.fixture
def records(tmp_path: Path, data: Path) -> Records:
    return open_records(tmp_path / "records", data)


def kept(records: Records, **changes: str) -> Export:
    names = {
        "data_version": EXPORT.data_version,
        "matches_sha256": sha256(MATCHES),
        "withheld_sha256": sha256(WITHHELD),
        "counts_sha256": sha256(COUNTS),
    }
    return records.kept_export(**names | changes)


def test_a_scoring_export_is_read_with_its_counts(data: Path) -> None:
    export = read_scoring_export(data)
    assert export == EXPORT
    assert export.counts_sha256 == sha256(COUNTS)


def test_the_other_commands_never_see_the_counts(data: Path) -> None:
    export = read_export(data)
    assert export == Export(MATCHES, WITHHELD)
    assert (export.counts, export.counts_sha256) == (None, None)


@pytest.mark.parametrize(
    ("gone", "named"),
    [
        (["withheld.csv"], "no withheld.csv,"),
        (["window_counts.json"], "no window_counts.json,"),
        (["withheld.csv", "window_counts.json"], "no withheld.csv and window_counts.json,"),
    ],
)
def test_a_scoring_export_without_one_of_its_files_is_refused(
    gone: list[str], named: str, data: Path
) -> None:
    for name in gone:
        (data / name).unlink()
    with pytest.raises(RecordsError, match=named):
        read_scoring_export(data)


@pytest.mark.parametrize("name", ["matches.csv", "withheld.csv", "window_counts.json"])
def test_a_broken_link_in_a_scoring_export_is_an_error(name: str, data: Path) -> None:
    (data / name).unlink()
    (data / name).symlink_to(data / "gone")
    with pytest.raises(FileNotFoundError):
        read_scoring_export(data)


@pytest.mark.parametrize("name", ["matches.csv", "withheld.csv", "window_counts.json"])
def test_every_path_is_checked_before_any_file_is_read(
    name: str, data: Path, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (data / name).rename(repo / name)
    (data / name).symlink_to(repo / name)

    def refuse(path: Path) -> bytes:
        raise AssertionError(f"{path} was read")

    monkeypatch.setattr(Path, "read_bytes", refuse)
    with pytest.raises(PrivatePathError):
        read_scoring_export(data)


def garbage(path: Path) -> None:
    path.write_bytes(b"\xff{")


def broken_link(path: Path) -> None:
    path.symlink_to(path.parent / "gone")


@pytest.mark.parametrize("spoil", [garbage, broken_link])
def test_a_broken_counts_file_changes_nothing_for_a_lock_and_a_count(
    spoil: Callable[[Path], None], place: Place
) -> None:
    spoil(place.data / "window_counts.json")
    record = place.lock().record
    assert record.matches_sha256 == sha256((place.data / "matches.csv").read_bytes())
    run = run_count(place.data, place.records, FakeClock(at(FIRST_LOCK + timedelta(weeks=1))))
    assert run.matches_sha256 == record.matches_sha256
    names = sorted(path.name for path in place.records.glob("exports/*/*"))
    assert names == ["matches.csv", f"withheld-{record.withheld_sha256[:12]}.csv"]


def test_the_counts_are_kept_beside_their_export_under_their_own_version(
    records: Records,
) -> None:
    other = Export(MATCHES, WITHHELD, b"other counts")
    for export in (EXPORT, EXPORT, other):
        records.keep_export(export)
    folder = records.root / "exports" / EXPORT.data_version
    assert (folder / f"window_counts-{sha256(COUNTS)[:12]}.json").read_bytes() == COUNTS
    assert (
        folder / f"window_counts-{sha256(b'other counts')[:12]}.json"
    ).read_bytes() == b"other counts"
    assert len(list(folder.iterdir())) == 4


def test_a_kept_export_is_read_back(records: Records) -> None:
    records.keep_export(EXPORT)
    records.keep_export(Export(MATCHES, b"later withheld", b"later counts"))
    assert kept(records) == EXPORT


@pytest.mark.parametrize("name", ["matches", "withheld", "window_counts"])
def test_a_kept_export_without_one_of_its_files_is_refused(name: str, records: Records) -> None:
    records.keep_export(EXPORT)
    [path] = (records.root / "exports").glob(f"*/{name}*")
    path.unlink()
    with pytest.raises(RecordsError, match=f"{path.name} is not there"):
        kept(records)


@pytest.mark.parametrize("name", ["matches", "withheld", "window_counts"])
def test_a_kept_export_that_was_changed_is_refused(name: str, records: Records) -> None:
    records.keep_export(EXPORT)
    [path] = (records.root / "exports").glob(f"*/{name}*")
    path.write_bytes(b"changed")
    with pytest.raises(RecordsError, match=f"{path.name} is not the file"):
        kept(records)


@pytest.mark.parametrize("field", ["matches_sha256", "withheld_sha256", "counts_sha256"])
def test_a_hash_with_the_same_start_is_not_enough(field: str, records: Records) -> None:
    records.keep_export(EXPORT)
    right = getattr(EXPORT, field)
    with pytest.raises(RecordsError, match="is not the file"):
        kept(records, **{field: right[:12] + "0" * 52})


def test_an_export_under_another_version_than_its_own_is_refused(records: Records) -> None:
    records.keep_export(EXPORT)
    (records.root / "exports" / EXPORT.data_version).rename(records.root / "exports" / ("0" * 12))
    with pytest.raises(RecordsError, match="data version"):
        kept(records, data_version="0" * 12)
