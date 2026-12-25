# SPDX-License-Identifier: AGPL-3.0-or-later
"""The records of monitoring whose count has no record any more, or that name another export."""

from datetime import date, timedelta

import pytest

from open_evaluation.monitor_record import MonitoringRecordError
from retention_repo import (
    EARLY,
    LATER,
    NEWEST,
    REPORTED,
    SCORED,
    WEEKLY,
    Kept,
    an_export,
    monitored,
    run_command,
)
from test_retention import HELD_UNTIL, OTHER, kept, kept_template, reason, rules

__all__ = ["kept", "kept_template"]  # fixtures

THIRD, FOURTH = date(2027, 3, 29), date(2027, 4, 5)
NO_REPORT = "cycle 2 uses it and has no report on main"
UNKNOWN = "no record shows whether the count of 2027-03-29 "
EITHER = f"{UNKNOWN}set the stopping date or reached a checkpoint"


@pytest.fixture
def lost(kept: Kept) -> Kept:
    """Cycle 2 has a count more, of which only monitoring has a record, and one after it."""
    kept.count(2, OTHER, THIRD)
    kept.count(2, an_export(10), FOURTH)
    kept.written_on(OTHER, THIRD)
    return kept


def lose_the_count(place: Kept) -> None:
    (place.store.counts_folder(2) / f"{THIRD}.json").unlink()


@pytest.mark.parametrize("export_kept", [True, False])
def test_a_record_without_its_count_holds_the_export(lost: Kept, export_kept: bool) -> None:
    lost.monitored_as(2, THIRD, export_kept=export_kept)
    lose_the_count(lost)
    assert reason(lost, OTHER) == f"{NO_REPORT}: {EITHER}"
    # The others are ordinary ones still.
    assert rules(lost, LATER)[NEWEST.data_version] == "next-count"
    lost.run(2, an_export(13), SCORED)
    lost.report(2, REPORTED)
    assert reason(lost, OTHER, HELD_UNTIL).endswith(f"through {HELD_UNTIL}: {EITHER}")
    assert rules(lost, HELD_UNTIL + timedelta(days=1))[OTHER.data_version] == "after-report"


def test_a_record_of_another_export_than_its_count_holds_both(lost: Kept) -> None:
    [wrong] = [run for run in lost.runs_of(2) if run.data_version == NEWEST.data_version]
    text = lost.monitoring_file(2, wrong.run_date).read_bytes()
    lost.monitoring_file(2, THIRD).write_bytes(text)
    for export in (OTHER, NEWEST):
        assert reason(lost, export) == f"{NO_REPORT}: {UNKNOWN}reached a checkpoint"


def test_a_look_without_its_count_is_known_to_the_later_ones(lost: Kept) -> None:
    lost.monitored_as(2, THIRD, 100)
    lost.monitored_as(2, FOURTH, scored=150)
    lose_the_count(lost)
    assert "checkpoint 100 was reached at the count of 2027-03-29" in reason(lost, OTHER)
    lost.count(2, an_export(11), date(2027, 4, 12))
    assert rules(lost, LATER)[an_export(10).data_version] == "next-count"


def test_a_damaged_record_without_its_count_is_refused(
    lost: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    """No record says which export it was, so any of them could be a used one."""
    lost.monitoring_file(2, THIRD).write_bytes(b"{")
    assert reason(lost, OTHER) == f"{NO_REPORT}: {UNKNOWN}reached a checkpoint"
    lose_the_count(lost)
    before = lost.state()
    with pytest.raises(
        MonitoringRecordError, match="2027-03-29 of cycle 2.*no record of its count"
    ):
        lost.read(LATER)
    assert run_command(lost, LATER, "--delete") == 2
    assert "cycles/README.md" in capsys.readouterr().err
    assert lost.state() == before


def test_a_record_with_its_count_is_judged_as_before(kept: Kept) -> None:
    [run] = [one for one in kept.runs_of(1) if one.run_date == EARLY]
    assert monitored(run).data_version == WEEKLY.data_version
    assert rules(kept, LATER)[WEEKLY.data_version] == "next-count"
