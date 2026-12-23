# SPDX-License-Identifier: AGPL-3.0-or-later
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from open_evaluation.clock import SessionError, session_date, utc_now

MONDAY = date(2027, 3, 15)


@pytest.mark.parametrize(
    "now",
    [
        datetime(2027, 3, 15, 0, 0, tzinfo=UTC),
        datetime(2027, 3, 15, 9, 59, 59, 999999, tzinfo=UTC),
        # Sunday evening in New York, and Monday evening in Auckland.
        datetime(2027, 3, 14, 22, 0, tzinfo=timezone(timedelta(hours=-4))),
        datetime(2027, 3, 15, 22, 0, tzinfo=timezone(timedelta(hours=13))),
    ],
)
def test_a_session_is_a_monday_before_ten_utc(now: datetime) -> None:
    assert session_date(now) == MONDAY


@pytest.mark.parametrize(
    "now",
    [
        datetime(2027, 3, 15, 10, 0, tzinfo=UTC),
        datetime(2027, 3, 15, 23, 59, tzinfo=UTC),
        datetime(2027, 3, 14, 9, 0, tzinfo=UTC),
        datetime(2027, 3, 16, 0, 0, tzinfo=UTC),
        # Monday morning in Auckland is still Sunday in UTC.
        datetime(2027, 3, 15, 9, 0, tzinfo=timezone(timedelta(hours=13))),
    ],
)
def test_any_other_time_is_refused(now: datetime) -> None:
    with pytest.raises(SessionError, match="Monday before 10:00 UTC"):
        session_date(now)


def test_a_time_without_a_zone_is_refused() -> None:
    with pytest.raises(SessionError, match="time zone"):
        session_date(datetime(2027, 3, 15, 9, 0))


def test_the_clock_gives_the_time_in_utc() -> None:
    assert utc_now().tzinfo is UTC
    assert abs(utc_now() - datetime.now(UTC)) < timedelta(seconds=5)
