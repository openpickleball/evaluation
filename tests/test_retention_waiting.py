# SPDX-License-Identifier: AGPL-3.0-or-later
"""A count that monitor still has to handle is named, whatever else holds its export.

Once the report of the cycle is written, it is too late to monitor the count.
"""

from datetime import date

import pytest

from retention_repo import LATER, NEWEST, Kept, an_export, run_command
from test_retention import OTHER, kept, kept_template, rules

__all__ = ["kept", "kept_template"]  # fixtures

THIRD, FOURTH, FIFTH = date(2027, 3, 29), date(2027, 4, 5), date(2027, 4, 12)
NEXT, LAST_ONE = an_export(10), an_export(11)
WAITS = "the count of {} of cycle 2 is not monitored yet"


def named(place: Kept, shown: pytest.CaptureFixture[str], day: date, *keep: str) -> None:
    """The export stays, its count of this day is named, and the command ends with an error."""
    [one] = [one for one in place.read(LATER, *keep).kept if one.waits]
    assert one.data_version == OTHER.data_version
    assert WAITS.format(day) in one.reason
    options = [text for version in keep for text in ("--keep", version)]
    assert run_command(place, LATER, *options) == 2
    error = shown.readouterr().err
    assert OTHER.data_version in error and "open-eval monitor" in error


def silent(place: Kept, *keep: str) -> None:
    assert not any(one.waits for one in place.read(LATER, *keep).kept)


def test_the_count_that_set_the_stopping_date_before_a_late_lock(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    stop = kept.count(2, OTHER, THIRD, stop=True, monitored=False)
    assert stop is not None
    kept.count(2, NEXT, FOURTH, stop=stop, monitored=False)
    kept.count(2, LAST_ONE, FIFTH, stop=stop, monitored=False)
    kept.lock(3, LAST_ONE, FIFTH)
    named(kept, capsys, THIRD)
    [why] = [one.reason for one in kept.read(LATER).kept if one.waits]
    assert "the count of 2027-03-29 set its stopping date" in why
    kept.monitor(2)
    silent(kept)


def test_the_second_of_two_counts_on_an_export_that_reached_a_checkpoint(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    kept.count(2, OTHER, THIRD, looks=(100,))
    kept.count(2, OTHER, FOURTH, monitored=False)
    kept.count(2, LAST_ONE, FIFTH, monitored=False)
    named(kept, capsys, FOURTH)


def test_a_count_whose_export_is_given_with_keep(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    kept.count(2, OTHER, THIRD, monitored=False)
    kept.count(2, NEXT, FOURTH, monitored=False)
    named(kept, capsys, THIRD, OTHER.data_version)


def test_a_count_whose_export_an_unfinished_lock_names(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    kept.count(2, OTHER, THIRD, monitored=False)
    kept.pending(3, OTHER, THIRD)
    kept.count(2, NEXT, FOURTH, monitored=False)
    named(kept, capsys, THIRD)


def test_an_earlier_count_on_the_export_of_the_last_one(
    kept: Kept, capsys: pytest.CaptureFixture[str]
) -> None:
    kept.count(2, OTHER, THIRD, monitored=False)
    kept.count(2, OTHER, FOURTH, monitored=False)
    named(kept, capsys, THIRD)


def test_the_last_count_was_only_just_made(kept: Kept) -> None:
    """The command never said anything of it, whatever holds its export."""
    kept.count(2, OTHER, THIRD, monitored=False)
    silent(kept)
    silent(kept, OTHER.data_version)
    kept.pending(3, OTHER, THIRD)
    silent(kept)
    assert run_command(kept, LATER) == 0


def test_an_export_that_goes_at_18_months_does_not_wait(kept: Kept) -> None:
    kept.count(2, OTHER, THIRD, stop=True, monitored=False)
    kept.count(2, NEXT, date(2028, 10, 2), stop=True, monitored=False)
    day = date(2028, 10, 9)
    assert rules(kept, day)[OTHER.data_version] == "eighteen-months"
    assert not any(one.waits for one in kept.read(day).kept)
    assert NEWEST.data_version in rules(kept, day)
