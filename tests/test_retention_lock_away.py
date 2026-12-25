# SPDX-License-Identifier: AGPL-3.0-or-later
"""Notes and corrections are only made once a lock is finished, so without it a part is away."""

import shutil
from datetime import date
from pathlib import Path

import pytest

from conftest import git
from lock_repo import Place, at
from open_evaluation.retention import Retention, RetentionError, read_retention
from relock_repo import WRONG, build_wrong, correct, release_template
from retention_repo import EARLY, LATER, NEWEST, Kept, run_command
from test_retention import kept, kept_template

__all__ = ["kept", "kept_template", "release_template"]  # fixtures

LEFT = ["notes/cycle-02/note-1.json", "corrections/cycle-02/r1.json"]
UNFINISHED = f"corrections/cycle-02/r1.pending-{'d' * 40}.json"
# More than 18 months after every export.
LONG_AFTER = date(2029, 6, 4)


@pytest.mark.parametrize("name", [*LEFT, UNFINISHED])
def test_nothing_is_deleted_when_only_this_is_left(
    name: str, kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    root = kept.store.root
    for part in ("counts", "locks", "scores", "monitoring"):
        shutil.rmtree(root / part / "cycle-02", ignore_errors=True)
    for repository in (kept.repo, kept.origin):
        git(repository, "tag", "-d", "cycle-02-lock")
    # Older than the last count that is left, so the next-count rule would take it.
    kept.written_on(NEWEST, EARLY)
    (root / name).parent.mkdir(parents=True)
    (root / name).write_bytes(b"{}")
    before = kept.state()
    with pytest.raises(RetentionError, match="has no lock of cycle 2, and there was one"):
        kept.read(LATER)
    for today in (LATER, LONG_AFTER):
        assert run_command(kept, today, "--delete") == 2
        assert "deleted: " not in capsys.readouterr().out
        assert kept.state() == before


def test_a_locked_cycle_with_both_is_an_ordinary_one(
    release_template: Place, tmp_path: Path, no_flush: None
) -> None:
    place = build_wrong(release_template, tmp_path, {1: WRONG["method_sha256"]})
    git(place.repo, "fetch", "-q", "origin")

    def read(today: date) -> Retention:
        return read_retention(place.records, place.repo, clock=lambda: at(today, hour=12))[1]

    days = (date(2027, 4, 20), LONG_AFTER)
    before = [(read(day).due, read(day).kept) for day in days]
    correct(place)
    place.store.add_note(1, b"{}")
    assert list(place.store.corrections(1)) == list(place.store.notes(1)) == [1]
    assert [(read(day).due, read(day).kept) for day in days] == before
    assert read(LONG_AFTER).due
    assert run_command(place, LONG_AFTER, "--delete") == 0
    assert place.store.exports() == {}
