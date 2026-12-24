# SPDX-License-Identifier: AGPL-3.0-or-later
"""The lock record of a cycle long ago is only needed for one comparison in the report."""

import pytest

from open_evaluation import OpenEvalError
from open_evaluation.score_sources import read_locks
from score_repo import ScorePlace
from test_older_windows import report, third

__all__ = ["third"]  # a fixture


@pytest.mark.parametrize("data", [None, b"{", b"{}"])
def test_a_window_without_its_lock_record_is_left_out_and_named(
    data: bytes | None, third: ScorePlace
) -> None:
    path = third.records / "locks/cycle-01/lock.json"
    path.unlink()
    if data is not None:
        path.write_bytes(data)
    text = report(third)
    assert (
        "The window of cycle 01 was not compared, because a lock record that gives its days is "
        "missing or cannot be used." in text
    )
    assert "The window of cycle 01 since" not in text
    assert "The window of cycle 02 since its export: 1 of its matches no longer count" in text


def test_the_lock_record_of_the_cycle_before_is_still_needed(third: ScorePlace) -> None:
    (third.records / "locks/cycle-02/lock.json").write_bytes(b"{}")
    with pytest.raises(OpenEvalError, match="exactly these fields"):
        read_locks(third.repo, third.remote(), third.store, 3)
