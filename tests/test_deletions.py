# SPDX-License-Identifier: AGPL-3.0-or-later
"""How an export goes for good, and how a deleted one is told from one that is only away."""

import shutil
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from export_rows import export_csv, export_row
from lock_repo import at
from open_evaluation.records import (
    DeletedExportError,
    Deletion,
    Export,
    MissingExportError,
    Records,
    RecordsError,
)
from open_evaluation.typed_json import encode

EXPORT = Export(export_csv(export_row(1)), b"counts")
OTHER = Export(export_csv(export_row(2)))
VERSION = EXPORT.data_version
MATCHES = f"exports/{VERSION}/matches.csv"
HISTORY = "locks/cycle-01/history.csv"
PREDICTIONS = "scores/cycle-01/run-1/predictions-candidate.csv"
DAY = date(2027, 7, 12)


@pytest.fixture
def records(tmp_path: Path, no_flush: None) -> Records:
    """An export with its counts, a lock and a run on it, and another export."""
    store = Records(tmp_path / "records")
    store.keep_export(EXPORT)
    store.keep_export(OTHER)
    store.write_pending(1, "a" * 40, b"lock", b"history")
    store.finish(1, "a" * 40)
    store.add_run(1, b"run")
    store.write_run_file(1, 1, "predictions-candidate.csv", b"codes")
    store.write_run_file(1, 1, "report/report.md", b"report")
    return store


def deletion(records: Records, **changes: object) -> Deletion:
    counts = next(records.export_folder(VERSION).glob("window_counts-*"))
    chosen = {
        "data_version": VERSION,
        "matches_sha256": EXPORT.matches_sha256,
        "first_day": date(2027, 3, 1),
        "deleted_at": at(DAY),
        "rule": "after-report",
        "files": (HISTORY, PREDICTIONS, f"exports/{VERSION}/{counts.name}", MATCHES),
    }
    return Deletion(**chosen | changes)


def everything(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


def refused(records: Records, one: Deletion, reason: str) -> None:
    before = everything(records.root)
    with pytest.raises(RecordsError, match=reason):
        records.delete_export(one)
    assert everything(records.root) == before


def test_a_deletion_removes_its_files_and_nothing_else(records: Records) -> None:
    one = deletion(records)
    before = everything(records.root)
    records.delete_export(one)
    record = f"deletions/{VERSION}-2027-07-12.json"
    left = {name: data for name, data in before.items() if name not in one.files}
    assert everything(records.root) == left | {record: encode(one)}
    assert not records.export_folder(VERSION).exists()
    assert records.exports().keys() == {OTHER.data_version}
    assert records.deletions(VERSION) == [one]
    assert records.deletions(OTHER.data_version) == []


def test_the_form_of_a_deletion_record_is_fixed(records: Records) -> None:
    one = deletion(records, files=(MATCHES,))
    assert (
        encode(one).decode()
        == f"""{{
  "data_version": "{VERSION}",
  "matches_sha256": "{EXPORT.matches_sha256}",
  "first_day": "2027-03-01",
  "deleted_at": "2027-07-12T09:00:00+00:00",
  "rule": "after-report",
  "files": [
    "{MATCHES}"
  ]
}}
"""
    )


def test_the_record_comes_first_and_the_matches_go_last(
    records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    one, gone = deletion(records), []
    real = Path.unlink

    def watched(path: Path, missing_ok: bool = False) -> None:
        if not path.name.startswith(".new-"):
            assert records.deletions(VERSION) == [one]
            gone.append(path.relative_to(records.root).as_posix())
        real(path, missing_ok)

    monkeypatch.setattr(Path, "unlink", watched)
    records.delete_export(one)
    assert gone == list(one.files)


@pytest.mark.parametrize("stopped_at", range(4))
@pytest.mark.parametrize("day", [DAY, date(2027, 7, 13)])
def test_a_deletion_that_stopped_is_finished_by_the_next(
    stopped_at: int, day: date, records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    one = deletion(records)
    real = Path.unlink

    def stop(path: Path, missing_ok: bool = False) -> None:
        if path == records.root / one.files[stopped_at]:
            raise KeyboardInterrupt
        real(path, missing_ok)

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(Path, "unlink", stop)
        records.delete_export(one)
    assert (records.root / MATCHES).exists()
    left = tuple(name for name in one.files if (records.root / name).exists())
    assert left == one.files[stopped_at:]
    records.delete_export(replace(one, deleted_at=at(day), files=left))
    assert not any((records.root / name).exists() for name in one.files)
    assert not records.export_folder(VERSION).exists()


def test_a_half_written_file_beside_the_matches_goes_too(records: Records) -> None:
    half = f"exports/{VERSION}/.new-abc"
    (records.root / half).write_bytes(b"codes")
    one = deletion(records)
    refused(records, one, "new-abc is not among the files")
    records.delete_export(replace(one, files=(half, *one.files)))
    assert not records.export_folder(VERSION).exists()


@pytest.mark.parametrize(
    "name",
    [
        "scores/cycle-01/run-1/run.json",
        "scores/cycle-01/run-1/failure.txt",
        "scores/cycle-01/run-1/report/report.md",
        "locks/cycle-01/lock.json",
        "counts/cycle-01/2027-03-08.json",
        f"exports/{OTHER.data_version}/matches.csv",
        f"exports/{VERSION}/../{OTHER.data_version}/matches.csv",
        "/etc/passwd",
        "../data/matches.csv",
    ],
)
def test_a_file_that_no_deletion_may_take_is_refused(name: str, records: Records) -> None:
    refused(records, deletion(records, files=(name, MATCHES)), "cannot be deleted")


def test_the_matches_have_to_be_last(records: Records) -> None:
    files = deletion(records).files
    refused(records, deletion(records, files=files[::-1]), "last")
    refused(records, deletion(records, files=files[:-1]), "not among the files")


def link_folder(path: Path, away: Path) -> None:
    path.parent.rename(away)
    path.parent.symlink_to(away)


def link_file(path: Path, away: Path) -> None:
    path.rename(away)
    path.symlink_to(away)


@pytest.mark.parametrize("name", [HISTORY, PREDICTIONS, MATCHES])
@pytest.mark.parametrize("link", [link_folder, link_file])
def test_a_link_on_the_way_to_a_file_is_refused(
    link: Callable[[Path, Path], None], name: str, records: Records, tmp_path: Path
) -> None:
    link(records.root / name, tmp_path / "away")
    refused(records, deletion(records), "link")


def test_other_matches_than_the_recorded_ones_are_refused(records: Records) -> None:
    one = deletion(records)
    (records.root / MATCHES).write_bytes(b"other")
    refused(records, one, "is not the file that the record names")


def test_another_deletion_of_the_same_day_is_refused(records: Records) -> None:
    one = deletion(records)
    records.delete_export(one)
    records.keep_export(EXPORT)
    refused(records, replace(one, rule="next-count"), "already has a record")
    more = (f"exports/{VERSION}/.new-abc", one.files[2], MATCHES)
    refused(records, replace(one, files=more), "already has a record")


# Deleted, or only away.


def ask(records: Records) -> list[Callable[[], object]]:
    named = (VERSION, EXPORT.matches_sha256)
    return [
        lambda: records.kept_export(*named),
        lambda: records.kept_export(*named, EXPORT.counts_sha256),
        lambda: records.kept_matches(*named),
    ]


def test_a_recorded_deletion_is_named_with_its_day_and_rule(records: Records) -> None:
    records.delete_export(deletion(records))
    for call in ask(records):
        with pytest.raises(DeletedExportError, match=f"{VERSION}.*2027-07-12.*90 days"):
            call()
    assert records.kept_files(VERSION, EXPORT.matches_sha256, EXPORT.counts_sha256) is None


def test_the_last_export_can_be_deleted_too(records: Records) -> None:
    shutil.rmtree(records.export_folder(OTHER.data_version))
    records.delete_export(deletion(records))
    assert records.exports() == {}
    with pytest.raises(DeletedExportError):
        records.kept_matches(VERSION, EXPORT.matches_sha256)


def test_an_export_that_was_deleted_by_hand_is_told_from_one_that_is_away(
    records: Records,
) -> None:
    named = (VERSION, EXPORT.matches_sha256)
    shutil.rmtree(records.export_folder(VERSION))
    with pytest.raises(MissingExportError) as error:
        records.kept_matches(*named)
    assert not isinstance(error.value, DeletedExportError)
    assert records.kept_files(*named, None) is None
    # With no export left and no record of a deletion, the disk may be away.
    shutil.rmtree(records.export_folder(OTHER.data_version))
    for call in (
        lambda: records.kept_matches(*named),
        lambda: records.kept_files(*named, None),
    ):
        with pytest.raises(RecordsError, match="Is its disk there") as error:
            call()
        assert not isinstance(error.value, MissingExportError)


def test_a_folder_of_exports_that_is_gone_is_never_a_deletion(records: Records) -> None:
    records.delete_export(deletion(records))
    shutil.rmtree(records.root / "exports")
    with pytest.raises(RecordsError, match="Is its disk there") as error:
        records.kept_matches(VERSION, EXPORT.matches_sha256)
    assert not isinstance(error.value, MissingExportError)


def test_an_export_that_was_read_again_is_there(records: Records) -> None:
    records.delete_export(deletion(records))
    records.keep_export(EXPORT)
    for call in ask(records):
        call()


@pytest.mark.parametrize(
    "spoil",
    [
        lambda path: path.write_bytes(b"{}"),
        lambda path: path.rename(path.with_name(f"{VERSION}-2027-07-13.json")),
        lambda path: path.rename(path.with_name(f"{OTHER.data_version}-2027-07-12.json")),
        lambda path: path.rename(path.with_name(f"{VERSION}-2027-13-12.json")),
    ],
)
def test_a_deletion_record_that_does_not_fit_its_name_is_refused(
    spoil: Callable[[Path], None], records: Records
) -> None:
    records.delete_export(deletion(records))
    [path] = (records.root / "deletions").iterdir()
    spoil(path)
    with pytest.raises(RecordsError, match="deletions"):
        [records.deletions(one) for one in (VERSION, OTHER.data_version)]


def test_the_latest_deletion_comes_last(records: Records) -> None:
    first = deletion(records)
    records.delete_export(first)
    records.keep_export(EXPORT)
    counts = first.files[2]
    later = replace(
        first, deleted_at=at(date(2028, 1, 3)), rule="next-count", files=(counts, MATCHES)
    )
    records.delete_export(later)
    assert records.deletions(VERSION) == [first, later]
    with pytest.raises(DeletedExportError, match="2028-01-03"):
        records.kept_matches(VERSION, EXPORT.matches_sha256)
