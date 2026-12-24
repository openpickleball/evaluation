# SPDX-License-Identifier: AGPL-3.0-or-later
"""The previous cycle's window is compared with the export of its public result only."""

import shutil

import pytest

from conftest import git
from lock_repo import FakeClock
from score_repo import BRANCH, HISTORY, LATER, WINDOW, ScorePlace, add_third_lock


@pytest.mark.parametrize("has_the_result", [False, True])
def test_a_run_on_another_export_does_not_stand_for_the_previous_result(
    has_the_result: bool, scoring: ScorePlace
) -> None:
    scoring.score()
    git(scoring.repo, "push", "-q", "origin", BRANCH)
    # The result is another machine's. This one only has deviations.
    shutil.rmtree(scoring.records / "scores")
    scoring.write_export((*HISTORY, *WINDOW[2:]))
    scoring.score(deviation="Another export.")
    if has_the_result:
        scoring.write_export()
        scoring.score(deviation="The export of the result.")
    add_third_lock(scoring)
    text = scoring.report(scoring.score(2, clock=FakeClock(LATER)).commit, folder="cycles/02")
    same = "1 of its matches no longer count and 1 count only now"
    none = "The window of the previous cycle was not compared"
    assert (none in text, same in text) == (not has_the_result, has_the_result)
