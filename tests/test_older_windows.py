# SPDX-License-Identifier: AGPL-3.0-or-later
"""A match of any scored window that is voided or corrected later is in the next report."""

import shutil
from datetime import date, timedelta

import pytest

from conftest import git
from lock_repo import FakeClock, at
from open_evaluation.export_day import export_time
from open_evaluation.window import Stop
from score_repo import AFTER as SECOND_WINDOW
from score_repo import (
    BRANCH,
    HISTORY,
    LATE,
    LATER,
    THIRD_LOCK,
    WINDOW,
    ScorePlace,
    add_third_lock,
)

THIRD_STOP, FOURTH_LOCK = date(2027, 4, 9), date(2027, 4, 12)
THIRD_EXPORT = export_time(THIRD_STOP, FOURTH_LOCK)


def row(number: int, day: date) -> dict[str, str]:
    """A match like one of the window's, with another code and date."""
    return WINDOW[0] | {"match_id": f"M-TEST-0000-{number:04d}", "played_on": str(day)}


THIRD_WINDOW = [row(400 + n, THIRD_LOCK + timedelta(days=1 + n)) for n in range(10)]


@pytest.fixture
def third(scoring: ScorePlace) -> ScorePlace:
    """Cycles 1 and 2 have their results, and cycle 3 can be scored."""
    scoring.score()
    git(scoring.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(scoring)
    scoring.score(2, clock=FakeClock(LATER))
    scoring.to_main()
    # What cycle 2 was scored on, but for one match of the second window and three of the first.
    first = [*WINDOW[3:], row(92, date(2027, 3, 7)), row(93, date(2027, 3, 8))]
    kept = [*HISTORY, LATE, *first, row(94, date(2027, 3, 9)), *SECOND_WINDOW[1:], *THIRD_WINDOW]
    scoring.write_data(*kept)
    scoring.write_run(FOURTH_LOCK, Stop(THIRD_STOP, True, FOURTH_LOCK, "c" * 12), cycle=3)
    scoring.lock(4, FakeClock(at(FOURTH_LOCK)))
    window = (THIRD_LOCK + timedelta(days=1), THIRD_STOP)
    scoring.write_export(kept, window=window, exported_at=THIRD_EXPORT)
    scoring.to_tag(3)
    return scoring


def report(place: ScorePlace) -> str:
    scored = place.score(3, clock=FakeClock(THIRD_EXPORT))
    return place.report(scored.commit, folder="cycles/03")


def test_each_scored_window_is_compared_with_the_export_of_the_cycle_before(
    third: ScorePlace,
) -> None:
    text = report(third)
    # The first window lost another match before, which the report of cycle 2 has.
    assert (
        "The window of cycle 01 since the export of cycle 02: 2 of its matches no longer count "
        "and 1 count only now." in text
    )
    assert "The window of cycle 02 since its export: 1 of its matches no longer count" in text


def test_a_report_says_that_no_window_was_compared_without_the_export(third: ScorePlace) -> None:
    shutil.rmtree(third.records / "exports" / third.runs(2)[1].data_version)
    text = report(third)
    assert "The window of the previous cycle was not compared" in text
    assert "neither were the older ones" in text
    assert "since its export" not in text
