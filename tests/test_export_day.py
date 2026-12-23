# SPDX-License-Identifier: AGPL-3.0-or-later
from datetime import UTC, date, datetime

import pytest

from open_evaluation.export_day import export_time

STOP = date(2027, 6, 1)


@pytest.mark.parametrize(
    ("next_lock", "day"),
    [
        # The next cycle locks in the session that found the stop, so the wait decides.
        (date(2027, 6, 7), date(2027, 7, 3)),
        (date(2027, 7, 2), date(2027, 7, 3)),
        (date(2027, 7, 3), date(2027, 7, 3)),
        # A lock that is later than the wait moves the export with it.
        (date(2027, 7, 4), date(2027, 7, 4)),
        (date(2027, 7, 12), date(2027, 7, 12)),
    ],
)
def test_the_export_waits_for_32_days_and_for_the_next_lock(next_lock: date, day: date) -> None:
    assert export_time(STOP, next_lock) == datetime(day.year, day.month, day.day, 12, tzinfo=UTC)


def test_the_export_time_is_in_utc() -> None:
    assert export_time(STOP, STOP).isoformat() == "2027-07-03T12:00:00+00:00"
