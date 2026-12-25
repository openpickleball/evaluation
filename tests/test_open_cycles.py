# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cycles are scored in order, also when the one just before was declared ended."""

from collections.abc import Mapping, Sequence
from datetime import date, timedelta

import pytest

from cycle_ends import activity, ended
from lock_repo import FIRST_LOCK, FakeClock, Place, at
from open_evaluation.export_day import export_time
from open_evaluation.score import ScoreError
from open_evaluation.window import Stop
from score_repo import HISTORY, ScorePlace, _days, add_third_lock
from test_ended_cycles_scored import REASON, back_to_the_first, refused, second_clock, unpublished
from test_late_locks_scored import scored_after_late_ones
from test_older_windows import FOURTH_LOCK, THIRD_EXPORT
from test_windows_after_ended_cycles import LAST, lock_the_fourth

__all__ = ["unpublished"]  # a fixture

SCORE_AGAIN = "run 2 on what the lock of cycle 1 fixed.*Score cycle 1 again, which publishes it"
SCORE_FIRST = "cycle 1 has no result on origin.*Score it first"


@pytest.fixture
def unscored(scoring: ScorePlace) -> ScorePlace:
    """Cycle 1 never ran, and cycle 2 can be scored."""
    add_third_lock(scoring)
    return scoring


def declare(place: ScorePlace, cycle: int) -> None:
    place.merge(ended(cycle, REASON), pull=False)


def lock_the_next(
    place: ScorePlace,
    cycle: int,
    own: date,
    history: Sequence[Mapping[str, str]],
    late: Mapping[int, date],
) -> FakeClock:
    """End this cycle, which locked on own, and give its export and a clock to score it by."""
    stop, following = own + timedelta(days=11), own + timedelta(weeks=2)
    rows = (*history, *_days(own + timedelta(days=1), stop, 600 + 100 * cycle))
    place.to_main()
    place.write_data(*rows)
    place.write_run(following, Stop(stop, True, following, "d" * 12), cycle=cycle)
    place.lock(cycle + 1, FakeClock(at(following)), lock_times=activity(late))
    due = export_time(stop, following)
    place.write_export(rows, window=(own + timedelta(days=1), stop), exported_at=due)
    place.to_tag(cycle)
    return FakeClock(due + timedelta(hours=1))


def score_the_first(place: ScorePlace) -> None:
    back_to_the_first(place)
    place.score()


def scores(place: ScorePlace, cycle: int, clock: FakeClock, **options: object) -> bool:
    place.score(cycle, clock=clock, **options)
    return f"refs/tags/cycle-{cycle:02d}-score" in place.remote()


def third_can_be_scored(place: ScorePlace) -> bool:
    place.write_export(LAST, window=(date(2027, 3, 30), date(2027, 4, 9)), exported_at=THIRD_EXPORT)
    place.to_tag(3)
    return scores(place, 3, FakeClock(THIRD_EXPORT))


def test_a_finished_run_that_is_not_public_stops_every_later_cycle(
    unpublished: ScorePlace,
) -> None:
    declare(unpublished, 2)
    lock_the_fourth(unpublished)
    refused(unpublished, SCORE_AGAIN, 3, clock=FakeClock(THIRD_EXPORT), submitter_check=None)
    score_the_first(unpublished)
    assert third_can_be_scored(unpublished)


def test_the_refusal_says_until_when_the_result_can_be_published(unpublished: ScorePlace) -> None:
    words = "Do that before its export is 18 months old"
    refused(unpublished, words, 2, clock=second_clock(), submitter_check=None)


def test_a_cycle_that_was_never_scored_stops_every_later_one(unscored: ScorePlace) -> None:
    declare(unscored, 2)
    lock_the_fourth(unscored)
    refused(unscored, SCORE_FIRST, 3, clock=FakeClock(THIRD_EXPORT), submitter_check=None)
    score_the_first(unscored)
    assert third_can_be_scored(unscored)


def test_declaring_that_cycle_ended_too_is_the_other_way_out(unscored: ScorePlace) -> None:
    declare(unscored, 2)
    lock_the_fourth(unscored)
    declare(unscored, 1)
    assert third_can_be_scored(unscored)


@pytest.mark.parametrize(
    ("place", "words"),
    [("unpublished", SCORE_AGAIN), ("unscored", SCORE_FIRST)],
    ids=["finished", "never scored"],
)
def test_two_declared_cycles_in_a_row_hide_no_open_one(
    place: str, words: str, request: pytest.FixtureRequest
) -> None:
    found: ScorePlace = request.getfixturevalue(place)
    declare(found, 2)
    lock_the_fourth(found)
    declare(found, 3)
    clock = lock_the_next(found, 4, FOURTH_LOCK, LAST, {})
    with pytest.raises(ScoreError, match=words):
        found.score(4, clock=clock, submitter_check=None)


@pytest.mark.parametrize("second_ended", [False, True])
def test_a_late_first_lock_stops_no_later_cycle(
    second_ended: bool, place: Place, no_flush: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    found, late = ScorePlace(place.folder), {1: FIRST_LOCK}
    if second_ended:
        # Cycle 2 has a lock and no run.
        with monkeypatch.context() as patch, pytest.raises(InterruptedError):
            patch.setattr(ScorePlace, "score", stop)
            scored_after_late_ones(found, 1)
        declare(found, 2)
    else:
        scored_after_late_ones(found, 1)
    clock = lock_the_next(found, 3, FIRST_LOCK + timedelta(weeks=3), HISTORY, late)
    assert scores(found, 3, clock, lock_times=activity(late))


def stop(*args: object, **options: object) -> None:
    raise InterruptedError
