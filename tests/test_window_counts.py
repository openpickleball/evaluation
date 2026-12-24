# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import get_args

import pytest

from open_evaluation.records import Export
from open_evaluation.window_counts import (
    COUNTS_FILE,
    DisputedChains,
    State,
    UnconfirmedChains,
    WindowCounts,
    WindowCountsError,
    WithheldChains,
    missed_expiry_days,
    parse_window_counts,
)

EXPORT = Export(b"matches")
START, STOP = date(2027, 3, 2), date(2027, 6, 1)
NOON = datetime(2027, 7, 5, 12, tzinfo=UTC)


def counts_file(**changes: object) -> dict[str, object]:
    """A valid window_counts.json of EXPORT, with the given changes."""
    return {
        "format": 1,
        "exported_at": "2027-07-05T12:00:00+00:00",
        "matches_sha256": hashlib.sha256(b"matches").hexdigest(),
        "withheld_sha256": None,
        "window_start": "2027-03-02",
        "stopping_date": "2027-06-01",
        "unconfirmed_window_matches": [unconfirmed(), unconfirmed(has_event=True, chains=1)],
        "corrected_window_chains": 0,
        "disputed_window_chains": [{"state": "pending", "chains": 2}],
        "withheld_window_chains": [{"state": "disputed", "chains": 3}],
        "expiry_runs": ["2027-07-04T03:31:00+00:00", "2027-07-05T03:30:00+00:00"],
        "overdue_window_matches": 0,
    } | changes


def unconfirmed(**changes: object) -> dict[str, object]:
    return {"state": "pending", "submitted_via": "user", "has_event": False, "chains": 5} | changes


def parse(**changes: object) -> WindowCounts:
    data = json.dumps(counts_file(**changes)).encode()
    return parse_window_counts(data, EXPORT, START, STOP)


def test_the_counts_are_read_with_their_types() -> None:
    assert parse() == WindowCounts(
        format=1,
        exported_at=NOON,
        matches_sha256=EXPORT.matches_sha256,
        withheld_sha256=None,
        window_start=START,
        stopping_date=STOP,
        unconfirmed_window_matches=(
            UnconfirmedChains("pending", "user", False, 5),
            UnconfirmedChains("pending", "user", True, 1),
        ),
        corrected_window_chains=0,
        disputed_window_chains=(DisputedChains("pending", 2),),
        withheld_window_chains=(WithheldChains("disputed", 3),),
        expiry_runs=(
            datetime(2027, 7, 4, 3, 31, tzinfo=UTC),
            datetime(2027, 7, 5, 3, 30, tzinfo=UTC),
        ),
        overdue_window_matches=0,
    )


def test_a_window_with_nothing_to_count_is_read() -> None:
    counts = parse(unconfirmed_window_matches=[], disputed_window_chains=[], expiry_runs=[])
    assert (counts.unconfirmed_window_matches, counts.disputed_window_chains) == ((), ())


def test_the_states_are_those_of_the_method() -> None:
    assert get_args(State) == (
        "held_duplicate",
        "pending",
        "disputed",
        "duplicate_voided",
        "dispute_expired",
        "moderator_voided",
        "organizer_voided",
        "voided_other",
    )


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"format": 2}, "format must be 1"),
        ({"format": True}, "format must be a whole number"),
        ({"matches_sha256": "0" * 64}, "matches_sha256 is not that of the matches.csv"),
        ({"withheld_sha256": "0" * 64}, "withheld_sha256 must be null"),
        ({"window_start": "2027-03-01"}, "window_start must be 2027-03-02"),
        ({"stopping_date": "2027-06-02"}, "stopping_date must be 2027-06-01"),
        (
            {"unconfirmed_window_matches": [unconfirmed(), unconfirmed(chains=7)]},
            "unconfirmed_window_matches.1 repeats a combination",
        ),
        (
            {"disputed_window_chains": [{"state": "pending", "chains": n} for n in (1, 2)]},
            "disputed_window_chains.1 repeats a combination",
        ),
        (
            {"unconfirmed_window_matches": [unconfirmed(chains=0)]},
            "unconfirmed_window_matches.0.chains must be 1 or more",
        ),
        (
            {"disputed_window_chains": [{"state": "pending", "chains": -1}]},
            "disputed_window_chains.0.chains must be 1 or more",
        ),
        ({"corrected_window_chains": -1}, "corrected_window_chains must be 0 or more"),
        ({"overdue_window_matches": -1}, "overdue_window_matches must be 0 or more"),
        (
            {"expiry_runs": ["2027-07-03T11:59:59+00:00"]},
            "expiry_runs.0 must be in the 48 hours before exported_at",
        ),
        (
            {"expiry_runs": ["2027-07-05T03:30:00+00:00", "2027-07-05T12:00:01+00:00"]},
            "expiry_runs.1 must be in the 48 hours before exported_at",
        ),
        (
            {"expiry_runs": ["2027-07-05T03:30:00+00:00", "2027-07-04T22:30:00-05:00"]},
            "expiry_runs.1 is listed twice",
        ),
        (
            {"unconfirmed_window_matches": [unconfirmed(state="counted")]},
            "unconfirmed_window_matches.0.state must be one of held_duplicate",
        ),
        (
            {"unconfirmed_window_matches": [unconfirmed(submitted_via="organizer")]},
            "unconfirmed_window_matches.0.submitted_via must be one of user, app",
        ),
        ({"exported_at": "2027-07-05T12:00:00"}, "exported_at must be a date and time with a UTC"),
        ({"extra": 1}, "must have exactly these fields"),
    ],
)
def test_other_counts_are_refused_by_field(changes: dict[str, object], reason: str) -> None:
    with pytest.raises(WindowCountsError) as error:
        parse(**changes)
    assert str(error.value).startswith(f"{COUNTS_FILE}: ")
    assert reason in str(error.value)


def test_another_format_is_named_before_its_fields() -> None:
    with pytest.raises(WindowCountsError, match="format must be 1"):
        parse_window_counts(b'{"format": 2, "other": 0}', EXPORT, START, STOP)


def test_a_file_that_is_not_json_is_refused() -> None:
    with pytest.raises(WindowCountsError, match="not valid JSON"):
        parse_window_counts(b"counts", EXPORT, START, STOP)


def test_the_48_hours_include_both_of_their_ends() -> None:
    ends = [NOON - timedelta(hours=48), NOON]
    assert parse(expiry_runs=[end.isoformat() for end in ends]).expiry_runs == tuple(ends)


def missed(exported_at: datetime, *runs: datetime) -> list[date]:
    return missed_expiry_days(replace(parse(), exported_at=exported_at, expiry_runs=runs))


def july(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2027, 7, day, hour, minute, tzinfo=UTC)


FOURTH, FIFTH = date(2027, 7, 4), date(2027, 7, 5)


@pytest.mark.parametrize(
    ("runs", "days"),
    [
        ([july(4, 3, 30), july(5, 3, 30)], []),
        ([july(4, 23, 59), july(5, 11)], []),
        ([july(5, 3, 31)], [FOURTH]),
        ([july(4, 3, 31)], [FIFTH]),
        ([], [FOURTH, FIFTH]),
        # A run before 03:30 is not that day's run, and two runs cover one day.
        ([july(4, 3, 31), july(5, 3, 29)], [FIFTH]),
        ([july(5, 3, 31), july(5, 5)], [FOURTH]),
        # The third is no longer looked at.
        ([july(3, 13), july(5, 3, 31)], [FOURTH]),
    ],
)
def test_an_export_at_noon_needs_the_runs_of_its_day_and_the_day_before(
    runs: list[datetime], days: list[date]
) -> None:
    assert missed(july(5, 12), *runs) == days


def test_an_export_before_the_run_of_its_day_needs_the_two_days_before() -> None:
    night = july(6, 2)
    assert missed(night, july(4, 3, 31), july(5, 3, 31)) == []
    assert missed(night, july(4, 3, 31)) == [FIFTH]
    assert missed(night, july(5, 3, 31)) == [FOURTH]
    assert missed(july(6, 3, 29), july(4, 3, 31), july(5, 3, 31)) == []
    assert missed(july(6, 3, 30), july(4, 3, 31), july(5, 3, 31)) == [date(2027, 7, 6)]


def test_the_days_are_those_of_utc_whatever_the_offset() -> None:
    counts = parse(
        # 02:00 UTC on 6 July, then 03:31 UTC on 4 July and on 5 July.
        exported_at="2027-07-05T21:00:00-05:00",
        expiry_runs=["2027-07-03T22:31:00-05:00", "2027-07-05T12:31:00+09:00"],
    )
    assert missed_expiry_days(counts) == []
    # 03:29 UTC on 5 July, which is before the run of that day.
    early = replace(counts, expiry_runs=(datetime.fromisoformat("2027-07-05T05:29:00+02:00"),))
    assert missed_expiry_days(early) == [FOURTH, FIFTH]
