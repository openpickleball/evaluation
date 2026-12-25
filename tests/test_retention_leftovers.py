# SPDX-License-Identifier: AGPL-3.0-or-later
"""Any folder of a cycle needs a finished lock of it, whatever the folder still holds."""

import shutil
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from conftest import git
from open_evaluation import records
from open_evaluation.retention import RetentionError
from retention_repo import EARLY, LAST, LATER, NEWEST, Kept, run_command
from test_retention import kept, kept_template

__all__ = ["kept", "kept_template"]  # fixtures

# More than 18 months after every export.
LONG_AFTER = date(2029, 6, 4)
# Every part of the records but these has a folder of a cycle only once its lock is finished.
WITHOUT_A_LOCK = {"exports", "deletions", "locks"}
NEED_A_LOCK = [part for part in records._PARTS.pattern.split("|") if part not in WITHOUT_A_LOCK]


@pytest.fixture
def cleared(kept: Kept) -> Kept:
    """Nothing is left of cycle 2 but its export, and origin has no tag of its lock."""
    for part in kept.store.root.iterdir():
        shutil.rmtree(part / "cycle-02", ignore_errors=True)
    for repository in (kept.repo, kept.origin):
        git(repository, "tag", "-d", "cycle-02-lock")
    kept.publish({"cycles/02/lock.md": None}, LAST)
    # Older than the last count that is left, so the next-count rule would take it.
    kept.written_on(NEWEST, EARLY)
    return kept


@pytest.fixture
def refused(capsys: pytest.CaptureFixture[str]) -> Callable[..., str]:
    """The command deletes nothing, also past 18 months, and gives this error."""

    def check(place: Kept, cycle: int, *folders: Path) -> str:
        before = place.state()
        with pytest.raises(RetentionError, match=f"has no lock of cycle {cycle}, and there was"):
            place.read(LATER)
        for today in (LATER, LONG_AFTER):
            capsys.readouterr()
            assert run_command(place, today, "--delete") == 2
            shown = capsys.readouterr()
            assert "deleted: " not in shown.out
            assert place.state() == before
        error = shown.err
        assert all(str(folder) in error for folder in folders) and "backup" in error
        assert f"If cycle {cycle} never locked" in error and "moved out" in error
        return error

    return check


def test_without_a_leftover_the_export_is_due(cleared: Kept) -> None:
    """So in the tests below only the leftover holds it."""
    assert NEWEST.data_version in {one.data_version for one in cleared.read(LATER).due}


@pytest.mark.parametrize("part", NEED_A_LOCK)
def test_an_empty_folder_in_any_part_is_refused(
    part: str, cleared: Kept, refused: Callable[..., str]
) -> None:
    folder = cleared.store.root / part / "cycle-02"
    folder.mkdir(parents=True)
    refused(cleared, 2, folder)


@pytest.mark.parametrize(
    "name",
    [
        "monitoring/cycle-02/2027-03-22.json.bak",
        "monitoring/cycle-02/.new-abc",
        "counts/cycle-02/2027-03-22.json.bak",
        "counts/cycle-02/.new-abc",
        "scores/cycle-02/run-1/report/report.md",
        "scores/cycle-02/run-1/failure.txt",
        "scores/cycle-02/run-1/submitters.csv",
        "notes/cycle-02/.new-abc",
        "corrections/cycle-02/.new-abc",
    ],
)
def test_a_file_that_is_no_record_is_refused_too(
    name: str, cleared: Kept, refused: Callable[..., str]
) -> None:
    path = cleared.store.root / name
    path.parent.mkdir(parents=True)
    path.write_bytes(b"x")
    refused(cleared, 2, cleared.store.root / Path(*Path(name).parts[:2]))


def test_the_refusal_names_every_folder(cleared: Kept, refused: Callable[..., str]) -> None:
    folders = [cleared.store.root / part / "cycle-02" for part in ("counts", "notes")]
    for folder in folders:
        folder.mkdir(parents=True)
    refused(cleared, 2, *folders)


@pytest.mark.parametrize("part", NEED_A_LOCK)
def test_a_stray_folder_has_a_way_out(part: str, kept: Kept, refused: Callable[..., str]) -> None:
    due = kept.read(LATER).due
    folder = kept.store.root / part / "cycle-03"
    folder.mkdir(parents=True)
    (folder / ".DS_Store").write_bytes(b"")
    refused(kept, 3, folder)
    shutil.rmtree(folder)
    assert kept.read(LATER).due == due
    assert run_command(kept, LATER, "--delete") == 0


def test_an_unfinished_lock_alone_is_no_leftover(cleared: Kept) -> None:
    cleared.pending(2, NEWEST, EARLY)
    found = {one.data_version: one.reason for one in cleared.read(LATER).kept}
    assert found[NEWEST.data_version] == "an unfinished lock of cycle 2 names it"
