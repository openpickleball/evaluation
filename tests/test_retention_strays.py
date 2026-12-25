# SPDX-License-Identifier: AGPL-3.0-or-later
"""Files under a name that no record leads to, and a deletion that a wrong clock recorded."""

from datetime import date, timedelta

import pytest

from lock_repo import at
from open_evaluation.records import Deletion, Export
from retention_repo import LATER, WEEKLY, Kept, an_export, run_command
from test_retention import kept, kept_template

__all__ = ["kept", "kept_template"]  # fixtures


@pytest.mark.parametrize(
    "name",
    [
        "locks/cycle-01.old/history.csv",
        "scores/cycle-01.old/run-1/submitters.csv",
        "scores/cycle-01/run-1.old/submitters.csv",
    ],
)
def test_a_copy_under_another_name_is_named(
    name: str, kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    path = kept.store.root / name
    path.parent.mkdir(parents=True)
    path.write_bytes(b"codes")
    assert run_command(kept, LATER, "--delete") == 2
    error = capsys.readouterr().err
    assert ".old" in error and "by hand" in error
    assert path.is_file()
    assert WEEKLY.data_version not in kept.store.exports()


def test_a_deletion_of_a_later_day_than_the_clock_is_refused(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    """Else an export that was read since would seem to be what that deletion left."""
    export: Export = an_export(77)
    version, old = export.data_version, date(2025, 3, 3)
    kept.store.keep_export(export)
    file = f"exports/{version}/matches.csv"
    wrong_day = at(LATER + timedelta(days=40))
    kept.store.delete_export(
        Deletion(version, export.matches_sha256, old, wrong_day, "eighteen-months", (file,))
    )
    kept.count(2, export, LATER)
    before = kept.state_of_records()
    assert run_command(kept, LATER, "--delete") == 2
    assert kept.state_of_records() == before
    assert "wait until" in capsys.readouterr().err
