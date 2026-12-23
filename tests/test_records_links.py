# SPDX-License-Identifier: AGPL-3.0-or-later
"""A link inside the records folder cannot lead a private file somewhere else."""

from datetime import timedelta
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FIRST_LOCK, FakeClock, Place, at
from open_evaluation.count import run_count
from open_evaluation.paths import PrivatePathError
from open_evaluation.records import RecordsError, open_records

COMMIT = "a" * 40


@pytest.fixture
def checkout(place: Place) -> Path:
    """An empty folder in another checkout."""
    top = place.folder / "public"
    top.mkdir()
    git(top, "init", "-q")
    (top / "inside").mkdir()
    return top / "inside"


def link(place: Place, name: str, target: Path) -> None:
    """Make a part of the records folder a link, with its content moved along if it exists."""
    part = place.records / name
    part.parent.mkdir(parents=True, exist_ok=True)
    if part.exists():
        part.rename(place.folder / "moved")
    part.symlink_to(target)


@pytest.mark.parametrize("name", ["locks", "exports"])
def test_a_lock_writes_nothing_through_a_link_into_a_checkout(
    name: str, place: Place, checkout: Path
) -> None:
    link(place, name, checkout)
    before = place.state()
    with pytest.raises(PrivatePathError):
        place.lock()
    assert list(checkout.iterdir()) == []
    assert place.state() == before


@pytest.mark.parametrize("name", ["counts", "counts/cycle-01", "exports"])
def test_a_count_writes_nothing_through_a_link_into_a_checkout(
    name: str, place: Place, checkout: Path
) -> None:
    place.lock()
    link(place, name, checkout)
    with pytest.raises(PrivatePathError):
        run_count(place.data, place.records, FakeClock(at(FIRST_LOCK + timedelta(weeks=1))))
    assert list(checkout.iterdir()) == []


@pytest.mark.parametrize("name", ["locks", "exports"])
def test_a_link_into_the_export_is_refused(name: str, place: Place) -> None:
    inside = place.data / "inside"
    inside.mkdir()
    link(place, name, inside)
    with pytest.raises(RecordsError, match="separate"):
        place.lock()
    assert list(inside.iterdir()) == []


def test_a_lock_is_not_finished_in_a_checkout(place: Place, checkout: Path) -> None:
    store = open_records(place.records, place.data)
    store.write_pending(1, COMMIT, b"lock", b"history")
    pending = place.records / "locks" / f"cycle-01.pending-{COMMIT}"
    pending.rename(checkout / pending.name)
    (place.records / "locks").rmdir()
    link(place, "locks", checkout)
    with pytest.raises(PrivatePathError):
        store.finish(1, COMMIT)
    assert not (checkout / "cycle-01").exists()
