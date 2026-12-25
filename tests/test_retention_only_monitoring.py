# SPDX-License-Identifier: AGPL-3.0-or-later
"""A cycle of which only the monitoring records are left, and origin has no tag of its lock."""

import shutil
from datetime import date

import pytest

from conftest import git
from open_evaluation.held_exports import read_held
from open_evaluation.monitor_record import MonitoringRecordError
from retention_repo import EARLY, LAST, LATER, NEWEST, Kept, run_command
from test_retention import kept, kept_template

__all__ = ["kept", "kept_template"]  # fixtures


@pytest.fixture
def left(kept: Kept) -> Kept:
    for part in ("counts", "locks", "scores"):
        shutil.rmtree(kept.store.root / part / "cycle-02", ignore_errors=True)
    for repository in (kept.repo, kept.origin):
        git(repository, "tag", "-d", "cycle-02-lock")
    # Older than the last count that is left, so the next-count rule would take it.
    kept.written_on(NEWEST, EARLY)
    return kept


@pytest.mark.parametrize("damaged", [False, True])
def test_nothing_is_deleted(left: Kept, damaged: bool, capsys: pytest.CaptureFixture[str]) -> None:
    if damaged:
        left.monitoring_file(2, LAST).write_bytes(b"{")
    before = left.state()
    with pytest.raises(MonitoringRecordError, match=f"{LAST} of cycle 2.*no record of its"):
        left.read(LATER)
    # The last day is past 18 months for every export.
    for today in (LATER, date(2029, 6, 4)):
        assert run_command(left, today, "--delete") == 2
        assert "deleted: " not in capsys.readouterr().out
        assert left.state() == before


def test_the_cycle_is_one_of_the_records(left: Kept) -> None:
    assert left.store.cycles() == [1, 2]


def test_the_list_of_exports_still_works(left: Kept) -> None:
    """A monitoring record names no export there, so none is said to be needed or missing."""
    held = read_held(left.store)
    assert held.exports[NEWEST.data_version] == ()
    assert held.missing == ()
