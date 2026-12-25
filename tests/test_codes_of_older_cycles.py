# SPDX-License-Identifier: AGPL-3.0-or-later
"""The reason of a declaration is checked with the codes of its own cycle, however old that is."""

from datetime import timedelta

import pytest

from conftest import git
from cycle_ends import ended
from lock_repo import FakeClock
from score_repo import LATER, ScorePlace, add_third_lock
from test_older_windows import THIRD_EXPORT
from test_unpublished_deviations import FULL, HIDDEN, WITH_CLUB, deviation
from test_windows_after_ended_cycles import lock_the_fourth


@pytest.mark.parametrize("public", [False, True])
def test_a_code_of_a_declared_cycle_stays_out_of_every_later_report(
    public: bool, scoring: ScorePlace
) -> None:
    """The report of cycle 3 compares with cycle 2 alone, and repeats the reason of cycle 1."""
    scoring.merge(ended(1, f"The matches of {HIDDEN} were wrong."), pull=False)
    scoring.write_export(WITH_CLUB)
    deviation(scoring, 1, public=public)
    scoring.write_export(FULL)
    deviation(scoring, 2, public=True)
    add_third_lock(scoring)
    scoring.score(2, clock=FakeClock(LATER))
    git(scoring.repo, "push", "-q", "origin", "refs/heads/score/cycle-02")
    lock_the_fourth(scoring)
    scored = scoring.score(3, clock=FakeClock(THIRD_EXPORT + timedelta(hours=1)))
    text = scoring.report(scored.commit, folder="cycles/03")
    assert HIDDEN not in text
    assert "Its reason is in the file `cycles/01/ended.json`" in text
