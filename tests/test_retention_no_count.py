# SPDX-License-Identifier: AGPL-3.0-or-later
"""A monitoring record whose count has no record any more: nothing is deleted until it is back.

The count said which export it read and whether it set the stopping date. The monitoring
record cannot stand for it, because it can be a copy or damaged itself.
"""

from collections.abc import Callable
from datetime import date, timedelta

import pytest

from open_evaluation.monitor_record import MonitoringRecordError, read_monitoring
from open_evaluation.records import Records
from retention_repo import (
    EARLY,
    LAST,
    LATER,
    NEWEST,
    WEEKLY,
    Kept,
    an_export,
    run_command,
)
from test_retention import OTHER, kept, kept_template, rules

__all__ = ["kept", "kept_template"]  # fixtures

THIRD, FOURTH, FIFTH = date(2027, 3, 29), date(2027, 4, 5), date(2027, 4, 12)
NEXT, LAST_ONE = an_export(10), an_export(11)


@pytest.fixture
def counted(kept: Kept) -> Kept:
    """Cycle 2 with two counts more, of which the first reached a checkpoint."""
    kept.count(2, OTHER, THIRD, looks=(100,))
    kept.count(2, NEXT, FOURTH)
    kept.written_on(OTHER, THIRD)
    return kept


def lose_the_count(place: Kept) -> bytes:
    path = place.store.counts_folder(2) / f"{THIRD}.json"
    data = path.read_bytes()
    path.unlink()
    return data


@pytest.fixture
def refused(capsys: pytest.CaptureFixture[str]) -> Callable[..., str]:
    """The command deletes nothing, ends with 2 and says which count to put back."""

    def check(place: Kept, today: date = LATER) -> str:
        before = place.state()
        for more in ((), ("--delete",)):
            capsys.readouterr()
            assert run_command(place, today, *more) == 2
            shown = capsys.readouterr()
            # Not even a list, which could be taken for a safe one.
            assert "due: " not in shown.out and "deleted: " not in shown.out
            for part in (str(THIRD), "cycle 2", str(place.store.counts_folder(2)), "backup"):
                assert part in shown.err
        assert place.state() == before
        with pytest.raises(MonitoringRecordError, match="no record of its count"):
            place.read(today)
        return shown.err

    return check


@pytest.mark.parametrize(("cycle", "day"), [(2, LAST), (1, EARLY)])
def test_a_copy_of_another_record_cannot_stand_for_the_count(
    counted: Kept, refused: Callable[..., str], cycle: int, day: date
) -> None:
    copy = counted.monitoring_file(cycle, day).read_bytes()
    counted.monitoring_file(2, THIRD).write_bytes(copy)
    lose_the_count(counted)
    refused(counted)


def test_a_wrong_data_version_cannot_stand_for_the_count(
    counted: Kept, refused: Callable[..., str]
) -> None:
    path = counted.monitoring_file(2, THIRD)
    data = path.read_bytes()
    wrong = data.replace(OTHER.data_version.encode(), b"0" * 12, 1)
    assert wrong != data
    path.write_bytes(wrong)
    lose_the_count(counted)
    refused(counted)


@pytest.mark.parametrize("damage", [False, True])
def test_a_record_of_its_own_day_is_refused_too(
    counted: Kept, refused: Callable[..., str], damage: bool
) -> None:
    if damage:
        counted.monitoring_file(2, THIRD).write_bytes(b"{")
    lose_the_count(counted)
    refused(counted)


def test_the_lost_count_set_the_stopping_date(kept: Kept, refused: Callable[..., str]) -> None:
    stop = kept.count(2, OTHER, THIRD, stop=True)
    assert stop is not None
    kept.count(2, NEXT, FOURTH, stop=stop)
    kept.count(2, LAST_ONE, FIFTH, stop=stop)
    kept.written_on(OTHER, THIRD)
    lose_the_count(kept)
    refused(kept)


def test_files_of_a_later_date_do_not_make_the_export_younger(
    counted: Kept, refused: Callable[..., str]
) -> None:
    """Without the count, only the date of the files says how old the export is."""
    counted.count(2, LAST_ONE, date(2028, 9, 25))
    today = date(2028, 12, 4)
    assert rules(counted, today)[OTHER.data_version] == "eighteen-months"
    counted.written_on(OTHER, date(2028, 1, 3))
    assert rules(counted, today)[OTHER.data_version] == "eighteen-months"
    lose_the_count(counted)
    refused(counted, today)


def test_it_does_not_send_a_person_to_monitor(kept: Kept, refused: Callable[..., str]) -> None:
    """A later count waits, and monitor refuses these records as well."""
    kept.count(2, OTHER, THIRD)
    kept.count(2, NEXT, FOURTH, monitored=False)
    kept.count(2, LAST_ONE, FIFTH, monitored=False)
    lose_the_count(kept)
    error = refused(kept)
    assert "Run open-eval monitor" not in error and "run monitor" not in error.lower()
    with pytest.raises(MonitoringRecordError):
        read_monitoring(kept.store, 2)


def test_with_the_count_back_it_works_as_before(counted: Kept, refused: Callable[..., str]) -> None:
    before = counted.read(LATER)
    data = lose_the_count(counted)
    refused(counted)
    (counted.store.counts_folder(2) / f"{THIRD}.json").write_bytes(data)
    after = counted.read(LATER)
    assert (after.due, after.kept, after.stuck, after.warnings) == (
        before.due,
        before.kept,
        before.stuck,
        before.warnings,
    )
    assert run_command(counted, LATER, "--delete") == 0
    left = counted.store.exports()
    assert OTHER.data_version in left
    assert WEEKLY.data_version not in left and NEWEST.data_version not in left


# What is no lost count.


@pytest.mark.parametrize("name", ["monitoring", "counts"])
def test_a_count_that_is_written_meanwhile_is_not_taken_for_a_lost_one(
    name: str, counted: Kept, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each time after these records are read, a count comes in and is monitored at once."""
    real = getattr(Records, name)
    added: list[date] = []

    def read(store: Records, cycle: int) -> object:
        found = real(store, cycle)
        if cycle == 2:
            added.append(FIFTH + timedelta(weeks=len(added)))
            with monkeypatch.context() as patch:
                patch.setattr(Records, name, real)
                counted.count(2, an_export(20 + len(added)), added[-1])
        return found

    monkeypatch.setattr(Records, name, read)
    assert counted.read(LATER).due
    assert added


def test_a_record_of_a_count_after_the_stopping_date_has_its_count(kept: Kept) -> None:
    """monitor never makes one. Its count is there, so nothing is lost."""
    stop = kept.count(2, OTHER, THIRD, stop=True)
    assert stop is not None
    kept.count(2, NEXT, FOURTH, stop=stop)
    kept.count(2, LAST_ONE, FIFTH, stop=stop)
    extra = kept.monitoring_file(2, FOURTH)
    assert not extra.exists()
    kept.monitored_as(2, FOURTH)
    assert rules(kept, LATER)[NEXT.data_version] == "next-count"
