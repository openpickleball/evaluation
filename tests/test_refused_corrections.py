# SPDX-License-Identifier: AGPL-3.0-or-later
"""A record of a correction that is there and that the disk refuses is named, and never a crash.

It is no missing record either. Of a cycle long ago it costs a comparison, and no score.
"""

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from conftest import git
from open_evaluation import OpenEvalError
from open_evaluation.paths import PrivatePathError
from open_evaluation.records import Records, RecordsError
from relock_repo import add_fourth_lock, release_template
from score_repo import ScorePlace
from test_correction_chain import older, older_template, read
from test_older_windows import report, third

__all__ = ["older", "older_template", "release_template", "third"]  # fixtures

COMMIT = "a" * 40
type Break = Callable[[Path], Path]


def link(record: Path) -> Path:
    record.unlink()
    record.symlink_to(record.parent / "no-disk")
    return record


def folder(record: Path) -> Path:
    record.unlink()
    record.mkdir()
    return record


def no_rights(record: Path) -> Path:
    record.chmod(0)
    return record


def no_rights_of_folder(record: Path) -> Path:
    record.parent.chmod(0)
    return record.parent


not_as_root = pytest.mark.skipif(os.geteuid() == 0, reason="root can read everything")
FAULTS = [
    link,
    folder,
    pytest.param(no_rights, marks=not_as_root),
    pytest.param(no_rights_of_folder, marks=not_as_root),
]


@contextmanager
def broken(records: Path, cycle: int, fault: Break) -> Iterator[Path]:
    """While this is open, the first correction of a cycle has the fault. It gives what is named."""
    record = records / f"corrections/cycle-{cycle:02d}/r1.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    if not record.exists():
        record.write_bytes(b"{}")
    try:
        yield fault(record)
    finally:
        # Else pytest cannot remove the folder.
        record.parent.chmod(0o700)


@pytest.mark.parametrize("fault", FAULTS)
def test_a_cycle_long_ago_stops_no_score(fault: Break, older: ScorePlace) -> None:
    add_fourth_lock(older)
    with broken(older.records, 1, fault):
        locks = read(older, 3)
    assert (locks.older_windows, locks.windows_left_out) == ((), (1,))
    assert locks.corrections == locks.untagged_corrections == ()
    assert locks.unread_corrections == ("cycle-01-lock-r1",)


def test_the_report_leaves_the_window_out(third: ScorePlace) -> None:
    with broken(third.records, 1, folder):
        text = " ".join(report(third).split())
    assert "not compared, because a lock record that gives its days is missing or cannot" in text


# The broken lock is the previous, the own and the next one of the score.
@pytest.mark.parametrize(("scored", "cycle"), [(2, 1), (1, 1), (1, 2)])
@pytest.mark.parametrize("fault", FAULTS)
def test_a_cycle_that_the_score_needs_is_named(
    fault: Break, scored: int, cycle: int, older: ScorePlace
) -> None:
    with broken(older.records, cycle, fault) as path, pytest.raises(RecordsError) as error:
        read(older, scored)
    assert str(path) in str(error.value)


@not_as_root
def test_the_folder_of_every_cycle_is_not_taken_for_an_empty_one(older: ScorePlace) -> None:
    folder = older.records / "corrections"
    folder.chmod(0)
    try:
        with pytest.raises(OpenEvalError, match="corrections/cycle-0. cannot be re"):
            older.store.corrections(1)
        with pytest.raises(OpenEvalError, match="corrections/cycle-0. cannot be re"):
            older.store.pending_corrections(2)
    finally:
        folder.chmod(0o700)


def test_a_link_into_a_checkout_refuses_every_score(older: ScorePlace, tmp_path: Path) -> None:
    """That is a fault of privacy, and no lost record."""
    add_fourth_lock(older)
    checkout = tmp_path / "public"
    checkout.mkdir()
    git(checkout, "init", "-q")
    path = older.records / "corrections/cycle-01"
    path.rename(older.records / "moved")
    path.symlink_to(checkout)
    with pytest.raises(PrivatePathError):
        read(older, 3)


@pytest.mark.parametrize("name", ["r1.json", f"r1.pending-{COMMIT}.json"])
@pytest.mark.parametrize("fault", [link, folder, pytest.param(no_rights, marks=not_as_root)])
def test_a_tagged_record_that_is_there_is_not_missing(
    fault: Break, name: str, tmp_path: Path
) -> None:
    store = Records(tmp_path / "records")
    path = tmp_path / "records/corrections/cycle-01" / name
    assert store.correction_at(1, 1, COMMIT) is None
    path.parent.mkdir(parents=True)
    assert store.correction_at(1, 1, COMMIT) is None
    path.write_bytes(b"{}")
    fault(path)
    with pytest.raises(RecordsError) as error:
        store.correction_at(1, 1, COMMIT)
    assert str(path) in str(error.value)


@not_as_root
def test_unfinished_corrections_that_cannot_be_listed_are_not_none(tmp_path: Path) -> None:
    store = Records(tmp_path / "records")
    with broken(store.root, 1, no_rights_of_folder) as path, pytest.raises(RecordsError) as error:
        store.pending_corrections(1)
    assert str(path) in str(error.value)
