# SPDX-License-Identifier: AGPL-3.0-or-later
from datetime import date, timedelta

import pytest
from open_engine import Config

from conftest import DAY, engine_match
from open_evaluation.window import (
    TARGET,
    Stop,
    eligible_dates,
    find_stop,
    missed_mondays,
    twelve_month_date,
)

START = date(2027, 3, 2)
END = date(2028, 3, 2)
VERSION = "0123456789ab"


def stop_of(dates: list[date], today: date, target: int = 3) -> Stop | None:
    return find_stop(dates, START, today, VERSION, target)


def days(*numbers: int) -> list[date]:
    return [START + timedelta(days=number) for number in numbers]


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (date(2027, 3, 2), date(2028, 3, 2)),
        (date(2027, 2, 28), date(2028, 2, 28)),
        (date(2028, 2, 29), date(2029, 2, 28)),
        (date(2026, 12, 31), date(2027, 12, 31)),
    ],
)
def test_the_window_lasts_twelve_months_at_most(start: date, end: date) -> None:
    assert twelve_month_date(start) == end


def test_the_target_is_400_matches() -> None:
    assert TARGET == 400
    dates = [START] * 399
    assert find_stop(dates, START, START, VERSION) is None
    assert find_stop([*dates, START], START, START, VERSION) is not None


def test_a_window_stays_open_below_the_target() -> None:
    assert stop_of(days(0, 5), date(2027, 6, 7)) is None
    assert stop_of(days(0, 5), END - timedelta(days=1)) is None


def test_the_stop_is_the_date_that_reached_the_target() -> None:
    today = date(2027, 3, 15)
    # The fourth match, on the stopping date, and the fifth, after it, move nothing.
    assert stop_of(days(0, 1, 6, 6, 9), today) == Stop(days(6)[0], True, today, VERSION)


@pytest.mark.parametrize("late", [0, 5])
def test_a_window_below_the_target_ends_after_twelve_months(late: int) -> None:
    today = END + timedelta(days=late)
    assert stop_of(days(0, 5), today) == Stop(END, False, today, VERSION)


@pytest.mark.parametrize(
    ("third", "stop"),
    [
        (END - timedelta(days=1), Stop(END - timedelta(days=1), True, date(2028, 3, 6), VERSION)),
        (END, Stop(END, True, date(2028, 3, 6), VERSION)),
        (END + timedelta(days=1), Stop(END, False, date(2028, 3, 6), VERSION)),
    ],
)
def test_a_late_run_never_stops_after_twelve_months(third: date, stop: Stop) -> None:
    assert stop_of([*days(0, 1), third], date(2028, 3, 6)) == stop


def test_only_eligible_matches_from_the_start_on_are_dated() -> None:
    cfg = Config.published("v1")
    matches = [engine_match(number, day=number) for number in range(1, 10)]
    # The first five are the players' burn-in, and the sixth is before the start.
    start = DAY + timedelta(days=7)
    assert eligible_dates(matches, cfg, start) == [DAY + timedelta(days=n) for n in (7, 8, 9)]


def test_missed_mondays_are_the_ones_without_a_run() -> None:
    lock = date(2027, 3, 1)
    runs = [date(2027, 3, 8), date(2027, 3, 29)]
    missed = [date(2027, 3, 15), date(2027, 3, 22), date(2027, 4, 5)]
    assert missed_mondays(lock, date(2027, 4, 12), runs) == missed
    assert missed_mondays(lock, date(2027, 3, 8), []) == []
