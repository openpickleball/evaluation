# SPDX-License-Identifier: AGPL-3.0-or-later
"""The records folder keeps every correction of a lock, and never replaces one."""

import os
import stat
from pathlib import Path

import pytest

from open_evaluation.paths import PrivatePathError
from open_evaluation.records import ExistingRecordError, Records, RecordsError

COMMIT, OTHER, THIRD = "a" * 40, "b" * 40, "c" * 40


@pytest.fixture
def records(tmp_path: Path) -> Records:
    return Records(tmp_path / "records")


def files_in(records: Records) -> dict[str, bytes]:
    return {
        path.relative_to(records.root).as_posix(): path.read_bytes()
        for path in records.root.rglob("*")
        if path.is_file()
    }


def test_an_unfinished_correction_becomes_final(records: Records) -> None:
    assert (records.corrections(1), records.pending_corrections(1)) == ({}, [])
    records.write_pending_correction(1, 1, COMMIT, b"first")
    assert records.corrections(1) == {}
    assert records.pending_corrections(1) == [(1, COMMIT)]
    assert records.pending_correction(1, 1, COMMIT) == b"first"
    records.finish_correction(1, 1, COMMIT)
    assert records.corrections(1) == {1: b"first"}
    assert files_in(records) == {"corrections/cycle-01/r1.json": b"first"}


def test_corrections_come_in_the_order_of_their_numbers(records: Records) -> None:
    for number in (10, 2, 1):
        records.write_pending_correction(12, number, COMMIT, str(number).encode())
        records.finish_correction(12, number, COMMIT)
    assert list(records.corrections(12).items()) == [(1, b"1"), (2, b"2"), (10, b"10")]
    # Another cycle has none.
    assert records.corrections(1) == {}


def test_finishing_drops_every_unfinished_one_of_the_same_number_only(records: Records) -> None:
    records.write_pending_correction(1, 1, OTHER, b"other")
    records.write_pending_correction(1, 1, COMMIT, b"first")
    records.write_pending_correction(1, 2, THIRD, b"second")
    records.write_pending_correction(2, 1, THIRD, b"next cycle")
    records.finish_correction(1, 1, COMMIT)
    assert records.pending_corrections(1) == [(2, THIRD)]
    assert records.pending_corrections(2) == [(1, THIRD)]


def test_finishing_can_be_done_again_after_a_crash_between_its_steps(records: Records) -> None:
    records.write_pending_correction(1, 1, COMMIT, b"first")
    records.finish_correction(1, 1, COMMIT)
    # The final record was written, and the unfinished ones are still there.
    records.write_pending_correction(1, 1, COMMIT, b"first")
    records.write_pending_correction(1, 1, OTHER, b"other")
    records.finish_correction(1, 1, COMMIT)
    assert files_in(records) == {"corrections/cycle-01/r1.json": b"first"}


def test_a_crash_while_the_others_are_dropped_leaves_the_own_one(
    records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without its own unfinished record, a second run could not know what to clean up."""
    records.write_pending_correction(1, 1, COMMIT, b"first")
    records.write_pending_correction(1, 1, OTHER, b"other")
    real = Path.unlink

    def stop_at_pending(path: Path, missing_ok: bool = False) -> None:
        if ".pending-" in path.name and COMMIT not in path.name:
            raise KeyboardInterrupt
        real(path, missing_ok)

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(Path, "unlink", stop_at_pending)
        records.finish_correction(1, 1, COMMIT)
    assert records.corrections(1) == {1: b"first"}
    assert (1, COMMIT) in records.pending_corrections(1)


def test_a_final_correction_is_never_replaced(records: Records) -> None:
    records.write_pending_correction(1, 1, COMMIT, b"first")
    records.finish_correction(1, 1, COMMIT)
    records.write_pending_correction(1, 1, OTHER, b"other")
    with pytest.raises(ExistingRecordError):
        records.finish_correction(1, 1, OTHER)
    assert records.corrections(1) == {1: b"first"}
    assert records.pending_correction(1, 1, OTHER) == b"other"


def test_an_unfinished_correction_is_kept_as_it_was_written(records: Records) -> None:
    records.write_pending_correction(1, 1, COMMIT, b"first")
    records.write_pending_correction(1, 1, COMMIT, b"first")
    with pytest.raises(RecordsError, match="another file"):
        records.write_pending_correction(1, 1, COMMIT, b"other")
    assert records.pending_correction(1, 1, COMMIT) == b"first"


def test_a_file_with_another_name_is_no_correction(records: Records) -> None:
    records.write_pending_correction(1, 1, COMMIT, b"first")
    records.finish_correction(1, 1, COMMIT)
    folder = records.root / "corrections/cycle-01"
    for name in (".new-abc", "r01.json", "r0.json", "r2.json~", "x.json", "r3.pending-.json"):
        (folder / name).write_bytes(b"x")
    assert records.corrections(1) == {1: b"first"}
    assert records.pending_corrections(1) == []


def test_finishing_what_another_process_finished_changes_nothing(records: Records) -> None:
    records.write_pending_correction(1, 1, COMMIT, b"first")
    records.finish_correction(1, 1, COMMIT)
    records.finish_correction(1, 1, COMMIT)
    assert files_in(records) == {"corrections/cycle-01/r1.json": b"first"}
    with pytest.raises(RecordsError, match="no record of correction 2 of cycle 1"):
        records.finish_correction(1, 2, COMMIT)


def test_the_disk_holds_the_name_of_every_new_folder_before_the_push(
    records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Else a power loss after the push could lose the only record of a public correction."""
    flushed: list[Path] = []
    monkeypatch.setattr("open_evaluation.records._flush", flushed.append)
    folders = {
        records.root,
        records.root / "corrections",
        records.root / "corrections/cycle-01",
    }
    # A run that was killed can have made the folders and not flushed them.
    for commit in (COMMIT, OTHER):
        flushed.clear()
        records.write_pending_correction(1, 1, commit, b"first")
        assert folders <= set(flushed)


def test_corrections_are_private_to_their_owner(records: Records) -> None:
    before = os.umask(0)
    try:
        records.write_pending_correction(1, 1, COMMIT, b"first")
        records.finish_correction(1, 1, COMMIT)
        records.write_pending_correction(1, 2, COMMIT, b"second")
    finally:
        os.umask(before)
    for path in (records.root, *records.root.rglob("*")):
        assert stat.S_IMODE(path.stat().st_mode) == (0o700 if path.is_dir() else 0o600), path


def test_a_link_into_a_checkout_is_refused(records: Records, repo: Path) -> None:
    records.root.mkdir()
    (records.root / "corrections").symlink_to(repo)
    with pytest.raises(PrivatePathError):
        records.write_pending_correction(1, 1, COMMIT, b"first")
    with pytest.raises(PrivatePathError):
        records.corrections(1)
    with pytest.raises(PrivatePathError):
        records.pending_corrections(1)
