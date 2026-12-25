# SPDX-License-Identifier: AGPL-3.0-or-later
"""Each window is compared since the newest export that a public report of it was made from."""

import csv
import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta

import pytest

from conftest import git
from cycle_ends import ended
from lock_repo import FakeClock
from score_repo import (
    AFTER,
    BRANCH,
    DUE,
    HISTORY,
    LATE,
    LATER,
    SECOND_LOCK,
    SECOND_STOP,
    STOP,
    THIRD_LOCK,
    WINDOW,
    ScorePlace,
    add_third_lock,
)
from test_ended_cycles_scored import REASON
from test_older_windows import FOURTH_LOCK, THIRD_EXPORT, THIRD_STOP, THIRD_WINDOW, row
from test_open_cycles import lock_the_next
from test_windows_after_ended_cycles import delete_the_export, lock_the_fourth

Rows = Sequence[Mapping[str, str]]

# The days of each window.
DAYS = {
    1: (date(2027, 3, 2), STOP),
    2: (SECOND_LOCK + timedelta(days=1), SECOND_STOP),
    3: (THIRD_LOCK + timedelta(days=1), THIRD_STOP),
}
# From the export of cycle 2 to this newer one of cycle 1, a match was voided and one added.
AFTER_THAT_OF_2 = LATER + timedelta(days=3)
OF_2 = (*HISTORY, LATE, *WINDOW, *AFTER)
OF_1 = (*HISTORY, LATE, WINDOW[0], *WINDOW[2:], row(92, date(2027, 3, 7)), *AFTER)
# The next one lacks two more of window 1 and one of window 2, and has one more of window 1.
CHANGED = (*HISTORY, LATE, WINDOW[0], *WINDOW[4:], row(92, date(2027, 3, 7)))
OF_3 = (*CHANGED, row(93, date(2027, 3, 8)), *AFTER[1:], *THIRD_WINDOW)
SINCE = re.compile(
    r"The window of cycle (\d\d) since (?:its export|the export of cycle (\d\d)): "
    r"(\d+) of its matches no longer count and (\d+) count only now"
)


def matches(place: ScorePlace, window: int) -> set[str]:
    """The matches of a window in the present export, read without the package."""
    first, last = map(str, DAYS[window])
    with (place.data / "matches.csv").open(newline="") as rows:
        return {
            one["match_id"] for one in csv.DictReader(rows) if first <= one["played_on"] <= last
        }


def all_windows(place: ScorePlace) -> dict[int, set[str]]:
    return {window: matches(place, window) for window in DAYS}


def counted(text: str) -> dict[int, tuple[int, int, int]]:
    """By window: the cycle of the export that it is compared with, and the two counts."""
    return {
        int(window): (int(since or window), int(gone), int(new))
        for window, since, gone, new in SINCE.findall(text)
    }


def expected(
    now: dict[int, set[str]], bases: dict[int, tuple[int, dict[int, set[str]]]]
) -> dict[int, tuple[int, int, int]]:
    return {
        window: (cycle, len(then[window] - now[window]), len(now[window] - then[window]))
        for window, (cycle, then) in bases.items()
    }


def finish_first(place: ScorePlace, how: str, rows: Rows, made: datetime) -> dict[int, set[str]]:
    """Give cycle 1 a public report on this export."""
    place.write_export(rows, exported_at=made)
    found, clock = all_windows(place), FakeClock(made + timedelta(hours=1))
    if how == "result":
        place.score(clock=clock)
        git(place.repo, "push", "-q", "origin", BRANCH)
        return found
    place.merge(ended(1, REASON), pull=False)
    scored = place.score(clock=clock, deviation="Try.")
    folder = "cycles/01/deviation-1"
    place.merge({f"{folder}/report.md": place.report(scored.commit, folder=folder)}, pull=False)
    return found


def export_of_second(place: ScorePlace) -> dict[int, set[str]]:
    add_third_lock(place)
    place.write_export(OF_2, window=DAYS[2], exported_at=LATER)
    return all_windows(place)


def score_second(place: ScorePlace) -> dict[int, set[str]]:
    found = export_of_second(place)
    place.score(2, clock=FakeClock(AFTER_THAT_OF_2 + timedelta(days=1)))
    git(place.repo, "push", "-q", "origin", "refs/heads/score/cycle-02")
    return found


def third_report(place: ScorePlace) -> tuple[str, dict[int, set[str]]]:
    lock_the_fourth(place)
    place.write_export(OF_3, window=DAYS[3], exported_at=THIRD_EXPORT)
    now = all_windows(place)
    scored = place.score(3, clock=FakeClock(THIRD_EXPORT + timedelta(hours=1)))
    return place.report(scored.commit, folder="cycles/03"), now


@pytest.mark.parametrize("how", ["result", "deviation"])
@pytest.mark.parametrize("newer", [False, True])
def test_a_window_is_compared_since_the_newest_public_export(
    how: str, newer: bool, scoring: ScorePlace
) -> None:
    """Not since that of the last cycle, when an earlier one was reported on a newer export."""
    first = finish_first(scoring, how, OF_1, AFTER_THAT_OF_2 if newer else DUE)
    second = score_second(scoring)
    text, now = third_report(scoring)
    bases = {1: (1, first) if newer else (2, second), 2: (2, second)}
    assert counted(text) == expected(now, bases)
    assert "not compared" not in text


@pytest.mark.parametrize("how", ["result", "deviation"])
def test_an_older_export_does_not_stand_for_a_newer_one_that_is_gone(
    how: str, scoring: ScorePlace
) -> None:
    finish_first(scoring, how, OF_1, AFTER_THAT_OF_2)
    second = score_second(scoring)
    delete_the_export(scoring, 1)
    text, now = third_report(scoring)
    assert counted(text) == expected(now, {2: (2, second)})
    assert (
        "The window of cycle 01 was not compared, because the export that it would be compared "
        "with is not there or cannot be read." in text
    )


@pytest.mark.parametrize("gone", [False, True])
@pytest.mark.parametrize("newer", [False, True])
def test_two_declared_cycles_between(newer: bool, gone: bool, scoring: ScorePlace) -> None:
    """Without the export of cycle 1, only one that is newer stands for it."""
    first = finish_first(scoring, "result", OF_1, AFTER_THAT_OF_2 if newer else DUE)
    second = export_of_second(scoring)
    scoring.fail_locked(2, clock=FakeClock(AFTER_THAT_OF_2 + timedelta(days=1)))
    scoring.merge(ended(2, REASON), pull=False)
    lock_the_fourth(scoring)
    scoring.write_export(OF_3, window=DAYS[3], exported_at=THIRD_EXPORT)
    third = all_windows(scoring)
    scoring.fail_locked(3, clock=FakeClock(THIRD_EXPORT + timedelta(hours=1)))
    scoring.merge(ended(3, REASON), pull=False)
    if gone:
        delete_the_export(scoring, 1)
    last = (*CHANGED[:-3], row(94, date(2027, 3, 9)), *AFTER[2:], *THIRD_WINDOW[1:])
    clock = lock_the_next(scoring, 4, FOURTH_LOCK, last, {})
    now = all_windows(scoring)
    text = scoring.report(scoring.score(4, clock=clock).commit, folder="cycles/04")
    stand_in = 3 if newer else 2
    base = (stand_in, third if newer else second) if gone else (1, first)
    assert counted(text) == expected(now, {1: base, 2: (2, second), 3: (3, third)})
    said = (
        "The changes to the window of cycle 01 between the export of cycle 01 and that of cycle "
        f"0{stand_in} were not compared"
    )
    assert (said in text) == gone


def test_the_reason_of_each_window_is_its_own(scoring: ScorePlace) -> None:
    """Window 1 has no export to compare with that was made in time, and window 2 has one."""
    finish_first(scoring, "result", OF_1, THIRD_EXPORT + timedelta(days=2))
    second = export_of_second(scoring)
    scoring.fail_locked(2, clock=FakeClock(THIRD_EXPORT + timedelta(days=3)))
    scoring.merge(ended(2, REASON), pull=False)
    lock_the_fourth(scoring)
    scoring.write_export(OF_3, window=DAYS[3], exported_at=THIRD_EXPORT)
    now = all_windows(scoring)
    scored = scoring.score(3, clock=FakeClock(THIRD_EXPORT + timedelta(days=4)))
    text = scoring.report(scored.commit, folder="cycles/03")
    assert counted(text) == expected(now, {2: (2, second)})
    assert (
        "The window of cycle 01 was not compared, because each export that it could be compared "
        "with was made after the one of this report." in text
    )
