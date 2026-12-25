# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a refusal advises when a cycle has a folder and no finished lock.

No advice may cost a record. So each test follows it, and the command then works as before.
"""

import shutil
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from conftest import git
from lock_repo import Place, at
from open_evaluation.retention import Retention, read_retention
from retention_repo import (
    EARLY,
    LAST,
    LATER,
    REPORTED,
    SCORED,
    Kept,
    an_export,
    run_command,
)
from test_retention import kept, kept_template

__all__ = ["kept", "kept_template"]  # fixtures

AWAY = "has no lock of cycle {}, and there was one, judging by"
NEVER = "If cycle {} never locked, that folder is not of these records, and can be moved out of the"
UNFINISHED = "the lock of cycle {} is unfinished"
RUN_LOCK = "Run open-eval lock for cycle {} again, which finishes it"


@pytest.fixture
def refusal(capsys: pytest.CaptureFixture[str]) -> Callable[..., str]:
    """The command changes nothing, and its error says nothing of removing a file."""

    def check(place: Kept | Place, today: date = LATER) -> str:
        root = place.store.root
        before = {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}
        capsys.readouterr()
        assert run_command(place, today, "--delete") == 2
        assert {path: path.read_bytes() for path in root.rglob("*") if path.is_file()} == before
        error = capsys.readouterr().err
        assert "delet" not in error.lower() and "by hand" not in error
        return error

    return check


def plans(found: Retention) -> tuple[object, ...]:
    return found.due, found.kept, found.stuck, found.warnings


def lock_tag(place: Kept, cycle: int) -> str:
    return git(place.repo, "rev-parse", f"cycle-{cycle:02d}-lock").strip()


def unfinish(place: Kept, cycle: int, commit: str) -> None:
    locks = place.store.root / "locks"
    (locks / f"cycle-{cycle:02d}").rename(locks / f"cycle-{cycle:02d}.pending-{commit}")


def drop_tag(place: Kept, cycle: int) -> None:
    for repository in (place.repo, place.origin):
        git(repository, "tag", "-d", f"cycle-{cycle:02d}-lock")


# The lock of the cycle is there, unfinished.


def test_the_real_lock_finishes_it(place: Place, refusal: Callable[..., str]) -> None:
    locked = place.lock()
    place.write_run(EARLY, None)
    today = date(2027, 3, 9)

    def read() -> tuple[object, ...]:
        clock = lambda: at(today, hour=12)  # noqa: E731
        return plans(read_retention(place.records, place.repo, clock=clock)[1])

    before = read()
    locks = place.records / "locks"
    (locks / "cycle-01").rename(locks / f"cycle-01.pending-{locked.commit}")
    error = refusal(place, today)
    assert UNFINISHED.format(1) in error and RUN_LOCK.format(1) in error
    # On any day, because its tag is on origin.
    assert place.lock(clock=lambda: at(today, hour=15)).commit == locked.commit
    assert read() == before


@pytest.mark.parametrize("lost", [False, True])
def test_the_records_of_an_unfinished_lock_stay(
    lost: bool, kept: Kept, refusal: Callable[..., str]
) -> None:
    kept.monitored_as(2, LAST, 100)
    before = plans(kept.read(LATER))
    commit = lock_tag(kept, 2)
    unfinish(kept, 2, commit)
    count = kept.store.counts_folder(2) / f"{LAST}.json"
    data = count.read_bytes()
    if lost:
        count.unlink()
    error = refusal(kept)
    assert UNFINISHED.format(2) in error and RUN_LOCK.format(2) in error
    assert ("no record of its count" in error) == lost
    if lost:
        count.write_bytes(data)
    kept.store.finish(2, commit)
    assert plans(kept.read(LATER)) == before


def test_an_unfinished_lock_that_origin_does_not_have(
    kept: Kept, refusal: Callable[..., str]
) -> None:
    """lock would make a new one then. So it is not named, and nothing is given up."""
    kept.pending(3, an_export(12), LAST)
    before = plans(kept.read(LATER))
    folder = kept.store.root / "notes/cycle-03"
    folder.mkdir(parents=True)
    error = refusal(kept)
    assert AWAY.format(3) in error and NEVER.format(3) in error and str(folder) in error
    assert "Run open-eval lock" not in error
    folder.rename(kept.folder / "moved")
    assert plans(kept.read(LATER)) == before


# Something public shows that the cycle locked.


@pytest.mark.parametrize("cycle", [1, 2])
def test_a_cycle_that_locked_needs_its_lock_back(
    cycle: int, kept: Kept, refusal: Callable[..., str]
) -> None:
    """Cycle 1 has a report and a later lock, and cycle 2 has only a report."""
    kept.run(2, an_export(13), SCORED)
    kept.report(2, REPORTED)
    before = plans(kept.read(LATER))
    commit = lock_tag(kept, cycle)
    lock = kept.store.root / f"locks/cycle-{cycle:02d}"
    lock.rename(kept.folder / "away")
    drop_tag(kept, cycle)
    error = refusal(kept)
    assert AWAY.format(cycle) in error and "encrypted backup" in error
    assert "never locked" not in error
    (kept.folder / "away").rename(lock)
    git(kept.repo, "tag", f"cycle-{cycle:02d}-lock", commit)
    git(kept.repo, "push", "-q", "origin", f"cycle-{cycle:02d}-lock")
    assert plans(kept.read(LATER)) == before


# Nothing public does, and the folder holds a record.


@pytest.mark.parametrize(
    ("name", "also"),
    [
        ("counts/cycle-03/2027-03-22.json", "a record in"),
        ("monitoring/cycle-03/2027-03-22.json", "there is a monitoring record of 2027-03-22"),
        ("scores/cycle-03/run-1/run.json", ""),
        ("notes/cycle-03/note-1.json", ""),
        ("corrections/cycle-03/r1.json", ""),
        (f"corrections/cycle-03/r1.pending-{'d' * 40}.json", ""),
    ],
)
def test_a_folder_with_a_record_can_be_moved_out(
    name: str, also: str, kept: Kept, refusal: Callable[..., str]
) -> None:
    before = plans(kept.read(LATER))
    path = kept.store.root / name
    path.parent.mkdir(parents=True)
    path.write_bytes(b"{")
    folder = kept.store.root / Path(*Path(name).parts[:2])
    error = refusal(kept)
    assert also in error
    assert AWAY.format(3) in error and str(folder) in error and "encrypted backup" in error
    assert NEVER.format(3) in error
    folder.rename(kept.folder / "moved")
    assert plans(kept.read(LATER)) == before


def test_a_record_that_can_be_read_is_one_too(kept: Kept, refusal: Callable[..., str]) -> None:
    before = plans(kept.read(LATER))
    folders = [kept.store.root / part / "cycle-03" for part in ("counts", "monitoring")]
    for folder in folders:
        shutil.copytree(folder.with_name("cycle-02"), folder)
    error = refusal(kept)
    assert "those folders are not of these records" in error
    for folder in folders:
        assert str(folder) in error
        folder.rename(kept.folder / folder.parent.name)
    assert plans(kept.read(LATER)) == before


def test_an_empty_folder_beside_a_record_is_not_given_up(
    kept: Kept, refusal: Callable[..., str]
) -> None:
    for part in ("counts", "notes"):
        (kept.store.root / part / "cycle-03").mkdir(parents=True)
    (kept.store.root / "notes/cycle-03/note-1.json").write_bytes(b"{}")
    assert "those folders are not of these records" in refusal(kept)
