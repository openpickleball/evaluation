# SPDX-License-Identifier: AGPL-3.0-or-later
"""The export behind a cycle that has only reports of deviations is that of the last public one."""

import shutil
from datetime import date, timedelta

import pytest

from cycle_ends import ended
from lock_repo import FakeClock
from open_evaluation.retention import DAYS_AFTER_REPORT
from retention_repo import LATER as LONG_AFTER
from retention_repo import SCORING, Kept, an_export
from score_repo import AFTER, HISTORY, LATE, LATER, WINDOW, ScorePlace, add_third_lock
from test_ended_cycles_scored import REASON
from test_retention import is_due, kept, kept_template, reason
from test_retention_ended import DECLARED, take_the_result_away

__all__ = ["kept", "kept_template"]  # fixtures

# The export of cycle 2 lacks one match of window 1 and has two new ones. The other export of
# cycle 1 lacked two more.
FULL = (*HISTORY, LATE, *WINDOW, *AFTER)
SHORT = (*HISTORY, LATE, WINDOW[0], *WINDOW[3:], *AFTER)
SINCE = "The window of cycle 01 since its export: 1 of its matches no longer count and"
SINCE_FULL, SINCE_SHORT = f"{SINCE} 2 count only now", f"{SINCE} 4 count only now"


def deviations(place: ScorePlace, *exports: tuple[dict[str, str], ...]) -> None:
    """Declare cycle 1 ended, and run a deviation of it on each of these exports."""
    place.merge(ended(1, REASON), pull=False)
    for number, rows in enumerate(exports, start=1):
        place.write_export(rows)
        place.score(deviation=f"Try {number}.")


def publish(place: ScorePlace, *numbers: int) -> None:
    files = {f"cycles/01/deviation-{number}/report.md": "Evidence.\n" for number in numbers}
    place.merge(files, pull=False)


def next_report(place: ScorePlace) -> str:
    add_third_lock(place)
    scored = place.score(2, clock=FakeClock(LATER))
    return place.report(scored.commit, folder="cycles/02")


@pytest.mark.parametrize(
    ("exports", "public", "words"),
    [
        ((SHORT, FULL), (2,), SINCE_FULL),
        ((SHORT, FULL), (1, 2), SINCE_FULL),
        ((SHORT, FULL), (1,), SINCE_SHORT),
        ((FULL, SHORT), (1, 2), SINCE_SHORT),
        # Without a public one, or with one that another machine made, it is the first run.
        ((SHORT, FULL), (), SINCE_SHORT),
        ((SHORT, FULL), (1, 7), SINCE_SHORT),
        ((SHORT, FULL), (2, 7), SINCE_SHORT),
    ],
    ids=["not the first", "last of two", "only the first", "shorter one last", "none", *"ab"],
)
def test_the_next_report_counts_against_the_last_public_one(
    exports: tuple[tuple[dict[str, str], ...], ...],
    public: tuple[int, ...],
    words: str,
    scoring: ScorePlace,
) -> None:
    deviations(scoring, *exports)
    if public:
        publish(scoring, *public)
    assert words in next_report(scoring)


def test_a_result_stands_before_every_deviation(scoring: ScorePlace) -> None:
    scoring.score()
    scoring.write_export(SHORT)
    scoring.score(deviation="Try 1.")
    publish(scoring, 1)
    assert SINCE_FULL in next_report(scoring)


# How long its export stays.

FIRST, SECOND = an_export(30), an_export(31)


def run_deviations(place: Kept, day: date) -> None:
    for number, export in enumerate((FIRST, SECOND), start=1):
        place.run(1, export, day, kind="deviation", reason="Try.", deviation_number=number)


def test_the_export_of_the_last_public_one_stays_for_the_next_cycle(kept: Kept) -> None:
    take_the_result_away(kept)
    shutil.rmtree(kept.store.run_folder(1, 1))
    run_deviations(kept, DECLARED)
    kept.publish(ended(1, REASON), DECLARED)
    kept.report(1, DECLARED, "deviation-2/report.md")
    after = DECLARED + timedelta(days=DAYS_AFTER_REPORT + 1)
    assert is_due(kept, FIRST, after)
    assert "cycle 2 uses it and has no report on main" in reason(kept, SECOND, after)


def test_without_a_public_one_that_of_the_first_run_stays(kept: Kept) -> None:
    take_the_result_away(kept)
    shutil.rmtree(kept.store.run_folder(1, 1))
    run_deviations(kept, DECLARED)
    kept.publish(ended(1, REASON), DECLARED)
    after = DECLARED + timedelta(days=DAYS_AFTER_REPORT + 1)
    assert is_due(kept, SECOND, after)
    assert "cycle 2 uses it" in reason(kept, FIRST, after)


def test_that_of_a_result_stays_and_not_that_of_a_later_deviation(kept: Kept) -> None:
    day = date(2027, 4, 20)
    run_deviations(kept, day)
    kept.report(1, day, "deviation-2/report.md")
    assert is_due(kept, SECOND, LONG_AFTER)
    assert "cycle 2 uses it" in reason(kept, SCORING, LONG_AFTER)
