# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two cycles on the stand-in, from weekly exports to the second lock."""

from datetime import date, timedelta

from open_engine import Config

from conftest import csv_bytes, git, withheld_row
from lock_repo import FakeClock, Place, at
from open_evaluation.check_cycles import check_cycles
from open_evaluation.count import CountRun, run_count
from open_evaluation.dataset import MatchRecord, write_matches
from open_evaluation.eligibility import eligible
from open_evaluation.standin import generate
from open_evaluation.window import Stop

FIRST = date(2026, 2, 2)


def export(place: Place, records: list[MatchRecord], day: date) -> None:
    """The matches that were played by this day, as a new export."""
    played = [record for record in records if record.match.played_on <= day]
    write_matches(place.data / "matches.csv", played)
    (place.data / "withheld.csv").write_bytes(csv_bytes(withheld_row(9001, 9001)))


def count_weekly(place: Place, records: list[MatchRecord]) -> CountRun:
    """Count every Monday after the first lock until a run sets the stop."""
    for week in range(1, 53):
        monday = FIRST + timedelta(weeks=week)
        export(place, records, monday)
        run = run_count(place.data, place.records, FakeClock(at(monday)))
        assert run.missed_mondays == ()
        if run.stop is not None:
            return run
    raise AssertionError("no run set a stopping date")


def test_two_cycles_on_the_stand_in(place: Place) -> None:
    records = generate(1)
    export(place, records, FIRST)
    first = place.lock(1, FakeClock(at(FIRST))).record
    assert first.history.last <= FIRST

    git(place.repo, "fetch", "-q", "origin")
    git(place.repo, "merge", "-q", "--no-ff", "-m", "Merge the lock", "origin/lock/cycle-01")
    assert check_cycles(place.repo, "HEAD^1") == []
    git(place.repo, "push", "-q", "origin", "main")

    run = count_weekly(place, records)
    # The whole file with its scores gives the same date.
    ledger = [record.match for record in records]
    window = [
        match.played_on
        for match in eligible(ledger, Config.published("v1"))
        if match.played_on > FIRST
    ]
    day = run.run_date
    assert run.stop == Stop(window[399], True, day, run.data_version)
    assert run.eligible_in_window == sum(date <= window[399] for date in window)
    assert day - timedelta(weeks=1) <= window[399] <= day

    second = place.lock(2, FakeClock(at(day, 9, 30))).record
    assert (second.lock_date, second.window_start) == (day, day + timedelta(days=1))
    assert second.previous == run.stop
    assert second.data_version == run.data_version
    assert second.history.matches > first.history.matches
    assert second.locked_release == first.locked_release
    assert place.store.locked_cycles() == [1, 2]
