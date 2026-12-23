# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from open_evaluation.deviations import Deviations, LateExport, LateLock, find_deviations
from report_data import COUNTS, DUE, LOCK_RECORD, STOPPED


def found(**changes: object) -> Deviations:
    fields = {
        "lock": LOCK_RECORD,
        "counts": COUNTS,
        "export_due": DUE,
        "missed_mondays": (),
        "history_added": 0,
        "history_removed": 0,
        "previous_window": None,
        "other_runs": (),
    } | changes
    return find_deviations(**fields)


def test_a_cycle_on_schedule_has_no_deviation() -> None:
    assert found() == Deviations((), None, None, 0, None, (), 0, 0, 0, None, ())


def test_a_lock_in_a_later_session_is_late() -> None:
    earlier = LOCK_RECORD.lock_date - timedelta(days=7)
    previous = replace(STOPPED, set_on=earlier)
    late = replace(LOCK_RECORD, previous=previous, late_reason="The machine was off.")
    expected = LateLock(earlier, LOCK_RECORD.lock_date, "The machine was off.")
    assert found(lock=late).late_lock == expected
    on_time = replace(late, previous=replace(previous, set_on=LOCK_RECORD.lock_date))
    assert found(lock=on_time).late_lock is None


def test_the_lock_gives_its_plan_and_the_rows_that_it_left_out() -> None:
    lock = replace(LOCK_RECORD, standard_plan_reason="stale_plan", rows_after_lock_date=3)
    assert found(lock=lock).standard_plan_reason == "stale_plan"
    assert found(lock=lock).rows_after_lock_date == 3


def test_an_export_is_late_from_the_next_minute_on() -> None:
    for late, expected in ((timedelta(seconds=59), False), (timedelta(minutes=1), True)):
        counts = replace(COUNTS, exported_at=DUE + late)
        assert (found(counts=counts).late_export is not None) is expected
    counts = replace(COUNTS, exported_at=DUE + timedelta(hours=2))
    assert found(counts=counts).late_export == LateExport(DUE, DUE + timedelta(hours=2))


def test_a_missed_expiry_run_comes_with_the_matches_that_it_left() -> None:
    counts = replace(COUNTS, expiry_runs=COUNTS.expiry_runs[:1], overdue_window_matches=4)
    assert found(counts=counts).missed_expiry_days == (DUE.date(),)
    assert found(counts=counts).overdue_window_matches == 4


def test_the_other_facts_are_kept_as_given() -> None:
    mondays = (date(2027, 3, 15),)
    given = found(missed_mondays=mondays, history_added=2, history_removed=1)
    assert (given.missed_mondays, given.history_added, given.history_removed) == (mondays, 2, 1)
    assert DUE.tzinfo is UTC
    assert isinstance(DUE, datetime)
