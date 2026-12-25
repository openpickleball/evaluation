# SPDX-License-Identifier: AGPL-3.0-or-later
"""The time of a lock at its score, and the cycles around one that locked too late."""

from datetime import date, datetime, timedelta

import pytest

from conftest import match_row
from cycle_ends import LATE_REASON, activity, elsewhere, ended, must_not_ask, silent, with_plan
from lock_repo import FIRST_LOCK, FakeClock, Place, at
from open_evaluation.export_day import export_time
from open_evaluation.lock_times import LockTimes, ask_github
from open_evaluation.score import ScoreError
from open_evaluation.score_export import known_codes
from open_evaluation.window import Stop
from score_repo import (
    AFTER,
    HISTORY,
    LATE,
    SCORE_TAG,
    SECOND_LOCK,
    WINDOW,
    ScorePlace,
    _days,
    add_third_lock,
    after_the_stop,
)

# Each kind of run that score knows.
KINDS = [{}, {"submitter_check": None}, {"deviation": "Try it."}]
THIRD = SECOND_LOCK + timedelta(weeks=1)


def refused(place: ScorePlace, match: str, cycle: int = 1, **options: object) -> None:
    """The score is refused, and it leaves everything as it was."""
    before = place.state()
    with pytest.raises(ScoreError, match=match):
        place.score(cycle, **options)
    assert place.state() == before


# The time of the lock.


@pytest.mark.parametrize("options", KINDS)
@pytest.mark.parametrize(
    ("ask", "words"),
    [
        (activity({1: FIRST_LOCK}), "never counts.*2027-03-01 10:00:00 UTC.*ended.json"),
        (elsewhere, "never counts.*first created at another commit.*ended.json"),
        (silent, "does not count until.*no answer"),
        (ask_github, "does not count until.*not on github.com"),
    ],
)
def test_nothing_is_scored_unless_github_shows_that_the_lock_was_in_time(
    ask: LockTimes, words: str, options: dict[str, object], scoring: ScorePlace
) -> None:
    refused(scoring, words, lock_times=ask, **options)


def test_a_lock_one_second_before_ten_is_scored(scoring: ScorePlace) -> None:
    asked = []

    def ask(address: str | None, ref: str, commit: str) -> datetime:
        asked.append((address, ref, commit))
        return at(FIRST_LOCK, 10) - timedelta(seconds=1)

    tag = scoring.remote()["refs/tags/cycle-01-lock"]
    assert scoring.score(lock_times=ask).record is not None
    assert set(asked) == {(str(scoring.origin), "refs/heads/lock/cycle-01", tag)}


@pytest.mark.parametrize("options", KINDS)
def test_a_cycle_that_is_declared_late_is_never_scored(
    options: dict[str, object], scoring: ScorePlace
) -> None:
    scoring.merge(ended(1), pull=False)
    refused(scoring, "never counts.*cycles/01/ended.json", lock_times=must_not_ask, **options)


def test_a_result_that_is_public_is_finished_without_a_question(scored_place: ScorePlace) -> None:
    assert scored_place.score(lock_times=must_not_ask).record is not None


# Around a late cycle.


def test_a_late_lock_is_replaced_and_its_window_is_no_window(scoring: ScorePlace) -> None:
    """Cycle 2 locks at 10:00, cycle 3 takes its place, and its report compares with cycle 1."""
    place, times = scoring, activity({2: SECOND_LOCK})
    place.to_main()
    place.write_data(*HISTORY, LATE, *WINDOW, *AFTER[:10])
    place.merge(ended(2))
    place.lock(3, FakeClock(at(THIRD)), late_reason=LATE_REASON, lock_times=times)
    place.merge_lock(3)

    # Cycle 1 keeps the export day that the late lock gave it.
    place.write_export()
    place.to_tag()
    place.score(lock_times=times)

    stop, fourth = date(2027, 4, 2), date(2027, 4, 5)
    rows = (*HISTORY, LATE, *WINDOW[1:], *AFTER, *_days(date(2027, 3, 27), stop, 401))
    place.to_main()
    place.write_data(*rows)
    place.write_run(fourth, Stop(stop, True, fourth, "c" * 12), cycle=3)
    place.lock(4, FakeClock(at(fourth)), lock_times=times)
    due = export_time(stop, fourth)
    place.write_export(rows, window=(THIRD + timedelta(days=1), stop), exported_at=due)
    after = FakeClock(due + timedelta(hours=1))
    place.to_tag(3)
    scored = place.score(3, clock=after, lock_times=times)
    text = place.report(scored.commit, folder="cycles/03")
    assert "Cycle 02 was declared ended without a result" in text and "locked late" in text
    assert "Late lock: the count of 2027-03-15 ended the previous cycle" in text
    # One match of the window of cycle 1 is gone, and cycle 2 has no window.
    assert "The window of cycle 01 since its export: 1 of its matches no longer count" in text
    assert "window of cycle 02" not in text
    assert "Between the lock of cycle 01 and the lock of cycle 03" in text


def scored_after_late_ones(place: ScorePlace, late: int) -> str:
    """Lock this many late cycles from the first on, then one in time, and give its report."""
    mondays = [FIRST_LOCK + timedelta(weeks=week) for week in range(late + 1)]
    times = activity(dict(enumerate(mondays[:-1], start=1)))
    cycle, own = late + 1, mondays[-1]
    place.write_data(*HISTORY)
    with_plan(place, 1)
    for number, monday in enumerate(mondays, start=1):
        if number > 1:
            place.merge(ended(number - 1))
            with_plan(place, number)
        place.lock(number, FakeClock(at(monday)), lock_times=times)
        place.merge_lock(number)
    stop = own + timedelta(days=11)
    rows = (*HISTORY, *_days(own + timedelta(days=1), stop, 501))
    following = own + timedelta(weeks=2)
    place.write_data(*rows)
    place.write_run(following, Stop(stop, True, following, "c" * 12), cycle=cycle)
    place.lock(cycle + 1, FakeClock(at(following)), lock_times=times)
    due = export_time(stop, following)
    place.write_export(rows, window=(own + timedelta(days=1), stop), exported_at=due)
    place.to_tag(cycle)
    scored = place.score(cycle, clock=FakeClock(due + timedelta(hours=1)), lock_times=times)
    assert f"refs/tags/cycle-{cycle:02d}-score" in place.remote()
    return place.report(scored.commit, folder=f"cycles/{cycle:02d}")


@pytest.mark.parametrize("late", [1, 2])
def test_the_first_cycle_that_counts_has_none_before_it(
    late: int, place: Place, no_flush: None
) -> None:
    text = scored_after_late_ones(ScorePlace(place.folder), late)
    for cycle in range(1, late + 1):
        assert f"Cycle {cycle:02d} was declared ended without a result" in text
        assert f"window of cycle {cycle:02d}" not in text


def test_a_lock_that_was_counted_cannot_be_declared_late(scoring: ScorePlace) -> None:
    """Cycle 3 locked by a count of cycle 2, so the window of cycle 2 was used."""
    add_third_lock(scoring)
    scoring.merge(ended(2), pull=False)
    fourth = date(2027, 4, 12)
    scoring.to_main()
    scoring.write_data(*HISTORY, *WINDOW, *AFTER, match_row(999, played_on="2027-04-09"))
    scoring.write_run(fourth, Stop(date(2027, 4, 9), True, fourth, "c" * 12), cycle=3)
    scoring.lock(4, FakeClock(at(fourth)), lock_times=activity({}))
    scoring.to_tag(3)
    late = FakeClock(at(date(2027, 6, 1)))
    refused(scoring, "contradict.*Ask the maintainer", 3, clock=late, submitter_check=None)


def test_the_cycle_before_a_late_one_is_still_scored(scoring: ScorePlace) -> None:
    scoring.merge(ended(2), pull=False)
    assert scoring.score(lock_times=activity({2: SECOND_LOCK})).record is not None
    assert SCORE_TAG in scoring.remote()


def test_a_text_after_a_late_cycle_is_checked_with_the_codes_of_the_one_before_it(
    scoring: ScorePlace,
) -> None:
    """A note on cycle 3 can name a match of the export that cycle 1 was scored on."""
    only_there = after_the_stop(399)
    scoring.write_export((*HISTORY, LATE, *WINDOW, *AFTER, only_there))
    scoring.score()
    scoring.to_main()
    scoring.write_data(*HISTORY, *WINDOW)
    scoring.merge(ended(2))
    given = {"late_reason": LATE_REASON, "lock_times": activity({2: SECOND_LOCK})}
    scoring.lock(3, FakeClock(at(THIRD)), **given)
    assert only_there["match_id"] in known_codes(scoring.store, 3)
