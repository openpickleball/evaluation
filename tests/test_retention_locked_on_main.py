# SPDX-License-Identifier: AGPL-3.0-or-later
"""The lock.md of a cycle on origin's main proves that it locked, and no advice is to delete.

Each test follows the advice, and the command then lists what it listed before.
"""

import shutil
from collections.abc import Callable
from datetime import date

import pytest

from conftest import git
from retention_repo import LAST, LATER, REPORTED, Kept, run_command
from test_retention import kept, kept_template

__all__ = ["kept", "kept_template"]  # fixtures

# More than 18 months after every export.
LONG_AFTER = date(2029, 6, 4)
COUNT = f"counts/cycle-02/{LAST}.json"


@pytest.fixture
def refusal(kept: Kept, capsys: pytest.CaptureFixture[str]) -> Callable[[], str]:
    """The command changes nothing, also past 18 months, and its error does not say to delete."""

    def check() -> str:
        before = kept.state()
        for today in (LATER, LONG_AFTER):
            capsys.readouterr()
            assert run_command(kept, today, "--delete") == 2
            assert kept.state() == before
        error = capsys.readouterr().err
        assert "delet" not in error.lower() and "by hand" not in error
        assert "encrypted backup" in error
        return error

    return check


def listed(place: Kept) -> tuple[object, ...]:
    found = place.read(LATER)
    return found.due, found.kept, found.stuck


def lose(place: Kept, *cycles: int) -> Callable[[], None]:
    """Take all of these cycles but their exports away, and give what puts it back."""
    root, backup = place.store.root, place.folder / "backup"
    shutil.copytree(root, backup)
    tags = {f"cycle-{cycle:02d}-lock" for cycle in cycles}
    commits = {tag: git(place.repo, "rev-parse", tag).strip() for tag in tags}
    for cycle in cycles:
        for part in root.iterdir():
            shutil.rmtree(part / f"cycle-{cycle:02d}", ignore_errors=True)
    for repository in (place.repo, place.origin):
        git(repository, "tag", "-d", *tags)

    def put_back() -> None:
        shutil.rmtree(root)
        shutil.copytree(backup, root)
        for tag, commit in commits.items():
            git(place.repo, "tag", tag, commit)
        git(place.repo, "push", "-q", "origin", *tags)

    return put_back


@pytest.mark.parametrize("folder", [None, "counts", "monitoring", "scores", "notes"])
def test_its_own_lock_file_proves_it(
    folder: str | None, kept: Kept, refusal: Callable[[], str]
) -> None:
    before = listed(kept)
    put_back = lose(kept, 2)
    if folder is not None:
        (kept.store.root / folder / "cycle-02").mkdir(parents=True)
    error = refusal()
    assert "has no lock of cycle 2, and there was one" in error
    assert "never locked" not in error
    put_back()
    assert listed(kept) == before


def test_the_file_of_a_correction_proves_it_too(kept: Kept, refusal: Callable[[], str]) -> None:
    kept.publish({"cycles/02/lock.md": None, "cycles/02/lock-r1.md": "Corrected.\n"}, LAST)
    lose(kept, 2)
    error = refusal()
    assert "has no lock of cycle 2, and there was one" in error and "never locked" not in error


@pytest.mark.parametrize("folder", [None, "counts"])
def test_that_of_a_later_cycle_proves_it(
    folder: str | None, kept: Kept, refusal: Callable[[], str]
) -> None:
    """Cycles lock in order. Nothing else on main tells of cycle 1 here."""
    git(kept.repo, "push", "-q", "origin", ":refs/tags/cycle-01-score")
    kept.publish({"cycles/01/lock.md": None, "cycles/01/report.md": None}, REPORTED)
    before = listed(kept)
    put_back = lose(kept, 1, 2)
    if folder is not None:
        (kept.store.root / folder / "cycle-01").mkdir(parents=True)
    error = refusal()
    assert "has no lock of cycle 1, and there was one" in error
    assert "never locked" not in error
    put_back()
    assert listed(kept) == before


def test_records_one_level_too_deep_are_not_given_up(
    kept: Kept, refusal: Callable[[], str]
) -> None:
    """No file on main tells of the cycle, and the folder itself has no record."""
    kept.publish({"cycles/02/lock.md": None}, LAST)
    before = listed(kept)
    put_back = lose(kept, 2)
    deeper = kept.store.root / "counts/cycle-02/cycle-02"
    shutil.copytree(kept.folder / "backup/counts/cycle-02", deeper)
    error = refusal()
    assert "has no lock of cycle 2, and there was one" in error
    assert "can be moved out of the records folder" in error
    put_back()
    assert listed(kept) == before


def test_a_damaged_count_of_an_unfinished_lock_gets_both_advices(
    kept: Kept, refusal: Callable[[], str]
) -> None:
    before = listed(kept)
    commit = git(kept.repo, "rev-parse", "cycle-02-lock").strip()
    locks = kept.store.root / "locks"
    (locks / "cycle-02").rename(locks / f"cycle-02.pending-{commit}")
    count = kept.store.root / COUNT
    data = count.read_bytes()
    count.write_bytes(b"{")
    error = refusal()
    assert "counts/cycle-02 cannot be read" in error and "Without a good copy see" in error
    assert "Run open-eval lock for cycle 2 again, which finishes it" in error
    count.write_bytes(data)
    kept.store.finish(2, commit)
    assert listed(kept) == before


# What is still no reason to refuse.


def test_an_unfinished_lock_with_its_file_on_main_is_none(kept: Kept) -> None:
    """Its tag is on origin, and the cycle has no folder but that of its lock."""
    commit = git(kept.repo, "rev-parse", "cycle-02-lock").strip()
    locks = kept.store.root / "locks"
    (locks / "cycle-02").rename(locks / f"cycle-02.pending-{commit}")
    for part in ("counts", "monitoring"):
        shutil.rmtree(kept.store.root / part / "cycle-02")
    assert kept.read(LATER).due


def test_a_finished_lock_is_none_before_and_after_its_merge(kept: Kept) -> None:
    merged = listed(kept)
    kept.publish({"cycles/02/lock.md": None}, LAST)
    assert listed(kept) == merged
