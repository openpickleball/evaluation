# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two exports with the same rows have one folder, and one record when it is deleted."""

from datetime import timedelta

from lock_repo import FakeClock
from open_evaluation.records import read_scoring_export
from score_repo import DUE, LATER, ScorePlace, add_third_lock
from test_base_of_each_window import all_windows, counted, expected
from test_times_of_deleted_exports import (
    FIRST_NOT_COMPARED,
    LATE_RUN,
    OF_1,
    delete,
    export_of_third,
    publish,
    score_first_late,
    third_text,
    version,
)


def test_the_day_of_the_older_one_is_not_taken_for_that_of_the_other(scoring: ScorePlace) -> None:
    """The record has the day of the first of them, and nothing says which one that was."""
    scoring.write_export(OF_1, exported_at=DUE + timedelta(hours=2))
    scoring.store.keep_export(read_scoring_export(scoring.data))
    score_first_late(scoring)
    add_third_lock(scoring)
    second = all_windows(scoring)
    scored = scoring.score(2, clock=FakeClock(max(LATER, LATE_RUN) + timedelta(days=1)))
    publish(scoring, scored.commit, 2)
    now = export_of_third(scoring)
    delete(scoring, version(scoring), DUE.date())
    text = third_text(scoring)
    assert counted(text) == expected(now, {2: (2, second)})
    assert FIRST_NOT_COMPARED in text
