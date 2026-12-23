# SPDX-License-Identifier: AGPL-3.0-or-later
"""A count after the first lock was stopped between its push and its record."""

from datetime import timedelta
from pathlib import Path

import pytest

from conftest import csv_bytes, match_row
from lock_repo import FIRST_LOCK, FakeClock, at
from open_evaluation.count import CountError, run_count
from open_evaluation.records import Records


def test_a_count_after_an_unfinished_first_lock_says_how_to_finish_it(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    (data / "matches.csv").write_bytes(csv_bytes(match_row(1)))
    records = Records(tmp_path / "records")
    records.write_pending(1, "a" * 40, b"{}", b"history")
    monday = FakeClock(at(FIRST_LOCK + timedelta(weeks=1)))
    with pytest.raises(CountError, match="lock of cycle 1 is unfinished.*Run lock again"):
        run_count(data, records.root, monday)
