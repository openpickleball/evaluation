# SPDX-License-Identifier: AGPL-3.0-or-later
"""Only the names that the records folder itself makes are known. Any other one is told."""

import shutil

import pytest

from retention_repo import LAST, LATER, NEWEST, WEEKLY, Kept, run_command
from test_retention import kept, kept_template
from test_retention_doubts import stopped_after_its_push

__all__ = ["kept", "kept_template"]  # fixtures

ABC = "locks/cycle-01.pending-abc.old"


def put(place: Kept, name: str, text: bytes = b"codes") -> None:
    path = place.store.root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text)


@pytest.mark.parametrize(
    ("name", "told"),
    [
        ("locks/cycle-01/history.csv.bak", None),
        ("locks/cycle-01/old/history.csv", "locks/cycle-01/old"),
        ("locks/cycle-01/.new-x/history.csv", "locks/cycle-01/.new-x"),
        (f"locks/cycle-02.pending-{'d' * 40}/history.csv.bak", None),
        (f"{ABC}/history.csv", ABC),
        ("locks/cycle-001/history.csv", "locks/cycle-001"),
        ("locks/cycle-00/history.csv", "locks/cycle-00"),
        ("locks/cycle-003/history.csv", "locks/cycle-003"),
        (f"locks/cycle-001.pending-{'d' * 40}/history.csv", f"locks/cycle-001.pending-{'d' * 40}"),
        ("scores/cycle-001/run-1/submitters.csv", "scores/cycle-001"),
        ("scores/cycle-01/run-01/submitters.csv", "scores/cycle-01/run-01"),
        ("exports.old/743b0aa2114e/matches.csv", "exports.old"),
        ("history.csv", None),
    ],
)
def test_a_name_that_the_store_never_makes_is_told(
    name: str, told: str | None, kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    put(kept, name)
    assert run_command(kept, LATER, "--delete") == 2
    error = capsys.readouterr().err
    assert f"{kept.store.root / (told or name)} has a name" in error
    assert (kept.store.root / name).is_file()
    assert WEEKLY.data_version not in kept.store.exports()


def test_a_copy_of_an_unfinished_lock_holds_no_export(kept: Kept) -> None:
    shutil.copytree(kept.store.root / "locks/cycle-01", kept.store.root / ABC)
    assert kept.store.pending(1) == []
    assert run_command(kept, LATER, "--delete") == 2
    assert not (kept.store.root / "locks/cycle-01/history.csv").exists()


def test_the_unfinished_locks_that_the_store_makes_are_still_found(kept: Kept) -> None:
    commit = "0123456789abcdef" * 2 + "01234567"
    kept.pending(3, NEWEST, LAST, commit)
    assert kept.store.pending(3) == [commit]
    assert kept.store.cycles() == [1, 2, 3]


# A damaged record of an unfinished lock.


def test_a_damaged_unfinished_lock_beside_a_finished_one_is_named(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    commit = "d" * 40
    kept.pending(2, NEWEST, LAST, commit)
    folder = kept.store.root / f"locks/cycle-02.pending-{commit}"
    (folder / "lock.json").write_text("{}")
    assert run_command(kept, LATER, "--delete") == 2
    assert f"{folder} cannot be read" in capsys.readouterr().err


@pytest.mark.parametrize("pushed", [True, False])
def test_a_damaged_unfinished_lock_without_a_finished_one_is_named(
    pushed: bool, kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    if pushed:
        folder = stopped_after_its_push(kept)
    else:
        kept.pending(3, NEWEST, LAST, "d" * 40)
        folder = kept.store.root / f"locks/cycle-03.pending-{'d' * 40}"
    (folder / "lock.json").write_text("{}")
    assert run_command(kept, LATER, "--delete") == 2
    assert f"{folder} cannot be read" in capsys.readouterr().err
