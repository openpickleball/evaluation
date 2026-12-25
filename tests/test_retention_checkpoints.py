# SPDX-License-Identifier: AGPL-3.0-or-later
"""The weekly exports that a cycle uses: one that set its stopping date or reached a checkpoint."""

from datetime import date, timedelta

import pytest

from open_evaluation.cli import main
from open_evaluation.monitor_record import MonitoringRecordError, read_monitoring
from retention_repo import (
    AT_SECOND_LOCK,
    EARLY,
    LATER,
    NEWEST,
    REPORTED,
    SCORED,
    SECOND_LOCK,
    WEEKLY,
    Kept,
    an_export,
    run_command,
)
from test_retention import HELD_UNTIL, OTHER, is_due, kept, kept_template, reason, rules

__all__ = ["kept", "kept_template"]  # fixtures

DAY = timedelta(days=1)
THIRD, FOURTH, FIFTH = date(2027, 3, 29), date(2027, 4, 5), date(2027, 4, 12)
NEXT, LAST_ONE = an_export(10), an_export(11)
NO_REPORT = "cycle 2 uses it and has no report on main"
UNKNOWN = "no record shows whether the count of {} reached a checkpoint"


def held_through_day_90(place: Kept, why: str) -> None:
    """The weekly export of cycle 1 stays through day 90 after the report, and goes on day 91."""
    held = f"cycle 1 uses it, so it stays through {HELD_UNTIL}: {why}"
    assert reason(place, WEEKLY, HELD_UNTIL) == held
    assert rules(place, HELD_UNTIL + DAY)[WEEKLY.data_version] == "after-report"


# A checkpoint.


def test_an_export_that_reached_two_checkpoints_stays_for_90_days(kept: Kept) -> None:
    kept.monitored_as(1, EARLY, 100, 200)
    assert len(read_monitoring(kept.store, 1)) == 2
    held_through_day_90(kept, "checkpoints 100 and 200 were reached at the count of 2027-03-08")


def test_the_last_report_starts_the_90_days_of_a_checkpoint(kept: Kept) -> None:
    kept.monitored_as(1, EARLY, 100)
    kept.report(1, REPORTED + timedelta(days=30), "deviation-1/report.md")
    until = HELD_UNTIL + timedelta(days=30)
    assert str(until) in reason(kept, WEEKLY, until)
    assert is_due(kept, WEEKLY, until + DAY)


def test_a_checkpoint_of_a_cycle_without_a_report_holds_its_export(kept: Kept) -> None:
    kept.count(2, OTHER, THIRD, looks=(100,))
    kept.count(2, NEXT, FOURTH)
    kept.count(2, LAST_ONE, FIFTH)
    why = "checkpoint 100 was reached at the count of 2027-03-29"
    assert reason(kept, OTHER) == f"{NO_REPORT}: {why}"
    # The count after it looked at nothing new, so its export is an ordinary one.
    assert rules(kept, LATER)[NEXT.data_version] == "next-count"


def test_a_look_is_refused_when_the_record_of_its_count_is_gone(kept: Kept) -> None:
    kept.monitored_as(1, EARLY, 100)
    kept.written_on(WEEKLY, EARLY)
    (kept.store.counts_folder(1) / f"{EARLY}.json").unlink()
    before = kept.state()
    with pytest.raises(MonitoringRecordError, match="2027-03-08 of cycle 1.*no record of its"):
        kept.read(HELD_UNTIL)
    assert run_command(kept, HELD_UNTIL + DAY, "--delete") == 2
    assert kept.state() == before


# The stopping date.


def test_a_late_lock_leaves_the_export_of_the_stopping_date_to_its_cycle(kept: Kept) -> None:
    stop = kept.count(2, OTHER, THIRD, stop=True)
    assert stop is not None
    kept.count(2, NEXT, FOURTH, stop=stop)
    kept.count(2, LAST_ONE, FIFTH, stop=stop)
    kept.lock(3, LAST_ONE, FIFTH)
    kept.count(3, an_export(12), date(2027, 4, 19))
    why = "the count of 2027-03-29 set its stopping date"
    assert reason(kept, OTHER) == f"{NO_REPORT}: {why}"
    # A count that only carries the date on set nothing, and monitor never looks at it.
    assert rules(kept, LATER)[NEXT.data_version] == "next-count"
    kept.run(2, an_export(13), SCORED)
    kept.report(2, REPORTED)
    assert reason(kept, OTHER, HELD_UNTIL).endswith(f"through {HELD_UNTIL}: {why}")
    assert rules(kept, HELD_UNTIL + DAY)[OTHER.data_version] == "after-report"


def test_a_later_count_still_names_the_export_of_the_stopping_date(kept: Kept) -> None:
    stop = kept.count(2, OTHER, THIRD, stop=True)
    assert stop is not None
    kept.count(2, NEXT, FOURTH, stop=stop)
    kept.count(2, LAST_ONE, FIFTH, stop=stop)
    kept.written_on(OTHER, THIRD)
    (kept.store.counts_folder(2) / f"{THIRD}.json").unlink()
    kept.monitoring_file(2, THIRD).unlink()
    assert "the count of 2027-03-29 set its stopping date" in reason(kept, OTHER)


# The records cannot show it.


def test_a_count_that_monitor_left_to_the_report_holds_its_export(kept: Kept) -> None:
    for day in (EARLY, SECOND_LOCK):
        kept.monitoring_file(1, day).unlink()
    held_through_day_90(kept, UNKNOWN.format(EARLY))


def test_a_count_whose_export_monitor_did_not_find_holds_it(kept: Kept) -> None:
    kept.monitored_as(1, EARLY, export_kept=False)
    assert len(read_monitoring(kept.store, 1)) == 2
    held_through_day_90(kept, UNKNOWN.format(EARLY))


def test_a_missing_record_between_two_others_holds_the_export(kept: Kept) -> None:
    kept.count(2, OTHER, THIRD)
    kept.count(2, NEXT, FOURTH)
    kept.count(2, LAST_ONE, FIFTH)
    assert rules(kept, LATER)[OTHER.data_version] == "next-count"
    kept.monitoring_file(2, THIRD).unlink()
    assert reason(kept, OTHER) == f"{NO_REPORT}: {UNKNOWN.format(THIRD)}"
    assert not any(one.waits for one in kept.read(LATER).kept)
    assert {NEWEST.data_version, NEXT.data_version} <= rules(kept, LATER).keys()
    kept.run(2, an_export(13), SCORED)
    kept.report(2, REPORTED)
    assert OTHER.data_version not in rules(kept, HELD_UNTIL)
    assert rules(kept, HELD_UNTIL + DAY)[OTHER.data_version] == "after-report"


@pytest.mark.parametrize("damage", ["no JSON", "another count", "a look left out"])
def test_a_record_that_monitoring_cannot_have_made_shows_nothing(kept: Kept, damage: str) -> None:
    path = kept.monitoring_file(1, EARLY)
    match damage:
        case "no JSON":
            path.write_bytes(b"{")
        case "another count":
            path.write_bytes(kept.monitoring_file(1, SECOND_LOCK).read_bytes())
        case _:
            kept.monitored_as(1, EARLY, scored=101)
    held_through_day_90(kept, UNKNOWN.format(EARLY))


# What goes before it, and what it leaves alone.


def test_the_18_months_end_each_of_these_holds(kept: Kept) -> None:
    kept.count(2, OTHER, THIRD, looks=(100,))
    kept.count(2, NEXT, FOURTH)
    kept.count(2, LAST_ONE, FIFTH, stop=True)
    kept.count(2, an_export(12), date(2027, 4, 19), stop=True)
    kept.monitoring_file(2, FOURTH).unlink()
    held = {one.data_version for one in (OTHER, NEXT, LAST_ONE)}
    assert not held & rules(kept, date(2028, 9, 18)).keys()
    found = rules(kept, date(2028, 10, 9))
    assert {found[one] for one in held} == {"eighteen-months"}


def test_an_ordinary_weekly_export_goes_at_the_next_count(kept: Kept) -> None:
    day = date(2027, 4, 19)
    kept.count(2, OTHER, day, looks=(100,))
    assert rules(kept, day) == {
        WEEKLY.data_version: "next-count",
        NEWEST.data_version: "next-count",
    }


def test_the_command_keeps_the_export_and_says_why(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    kept.monitored_as(1, EARLY, 100)
    assert run_command(kept, HELD_UNTIL, "--delete") == 0
    shown = capsys.readouterr().out
    assert "checkpoint 100 was reached at the count of 2027-03-08" in shown
    assert WEEKLY.data_version in kept.store.exports()
    assert run_command(kept, HELD_UNTIL + DAY, "--delete") == 0
    assert WEEKLY.data_version not in kept.store.exports()
    assert AT_SECOND_LOCK.data_version in kept.store.exports()


def test_the_list_of_exports_tells_of_these_uses(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["exports", "--records", str(kept.store.root)]) == 0
    last = capsys.readouterr().out.splitlines()[-1]
    assert "set a stopping date" in last and "reached a checkpoint" in last
