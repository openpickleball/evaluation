# SPDX-License-Identifier: AGPL-3.0-or-later
"""A finished run whose result is not public stops every later cycle, however old it is."""

import pytest

from cycle_ends import ended
from lock_repo import FakeClock
from open_evaluation.ended import finished_run
from open_evaluation.score import Scored, ScoreError, SubmittersListed
from score_repo import LATER, ScorePlace, add_third_lock
from test_ended_cycles_scored import REASON, back_to_the_first, refused, stop_a_run
from test_older_windows import THIRD_EXPORT
from test_open_cycles import SCORE_AGAIN, score_the_first, third_can_be_scored
from test_windows_after_ended_cycles import lock_the_fourth

THIRD = FakeClock(THIRD_EXPORT)
AGAIN = SCORE_AGAIN.replace("run 2", "run [0-9]")


@pytest.fixture
def settled(scoring: ScorePlace) -> ScorePlace:
    """Cycle 1 has a failed run and the report of a deviation, and cycle 2 has its result."""
    scoring.fail_locked()
    scoring.merge({"cycles/01/deviation-1/report.md": "Evidence.\n"}, pull=False)
    add_third_lock(scoring)
    scoring.score(2, clock=FakeClock(LATER))
    return scoring


@pytest.fixture
def waiting(settled: ScorePlace) -> ScorePlace:
    """The locked run of cycle 1 was repeated after that and finished, and its push failed."""
    back_to_the_first(settled)
    stop_a_run(settled, "_push", ScoreError("the push failed"))
    assert finished_run(settled.store, 1) is not None
    return settled


@pytest.mark.parametrize("declared", [False, True])
def test_it_stops_a_later_cycle_behind_a_result(declared: bool, waiting: ScorePlace) -> None:
    if declared:
        waiting.merge(ended(1, REASON), pull=False)
    lock_the_fourth(waiting)
    refused(waiting, AGAIN, 3, clock=THIRD, submitter_check=None)
    refused(waiting, AGAIN, 3, clock=THIRD)
    score_the_first(waiting)
    assert third_can_be_scored(waiting)


def test_the_oldest_one_is_named_first(waiting: ScorePlace) -> None:
    waiting.merge(ended(2, REASON), pull=False)
    lock_the_fourth(waiting)
    with pytest.raises(ScoreError, match="Score cycle 1 again"):
        waiting.score(3, clock=THIRD, submitter_check=None)


def test_nothing_else_is_stopped(waiting: ScorePlace) -> None:
    """Not a look at the cycle itself, the finishing of a public result, or a deviation."""
    assert isinstance(waiting.score(submitter_check=None), SubmittersListed)
    waiting.to_tag(2)
    assert isinstance(waiting.score(2, clock=FakeClock(LATER)), Scored)
    waiting.merge(ended(3, REASON), pull=False)
    lock_the_fourth(waiting)
    evidence = waiting.score(3, clock=THIRD, deviation="Another machine.")
    assert isinstance(evidence, Scored) and evidence.record is None


def test_an_old_run_that_did_not_finish_stops_nothing(settled: ScorePlace) -> None:
    back_to_the_first(settled)
    stop_a_run(settled, "build_cycle_data", KeyboardInterrupt())
    lock_the_fourth(settled)
    assert third_can_be_scored(settled)
