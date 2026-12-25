# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cycles lock in order, so a later lock shows that a cycle locked, also without a report."""

import pytest

from conftest import git
from retention_repo import LATER, REPORTED, Kept, run_command
from test_retention import kept, kept_template

__all__ = ["kept", "kept_template"]  # fixtures


def test_a_later_lock_shows_that_the_cycle_locked(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    kept.publish({"cycles/01/report.md": None}, REPORTED)
    (kept.store.root / "locks/cycle-01").rename(kept.folder / "away")
    for repository in (kept.repo, kept.origin):
        git(repository, "tag", "-d", "cycle-01-lock")
    before = kept.state()
    assert run_command(kept, LATER, "--delete") == 2
    assert kept.state() == before
    error = capsys.readouterr().err
    assert "has no lock of cycle 1, and there was one" in error and "encrypted backup" in error
    assert "never locked" not in error and "by hand" not in error
