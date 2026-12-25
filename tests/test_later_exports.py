# SPDX-License-Identifier: AGPL-3.0-or-later
"""A report never counts backwards: an export made after its own is never what it compares with."""

import csv
import re
import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import git
from cycle_ends import ended
from lock_repo import FakeClock
from open_evaluation.retention import DAYS_AFTER_REPORT
from retention_repo import Kept, an_export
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
    WINDOW,
    ScorePlace,
    add_third_lock,
)
from test_ended_cycles_scored import REASON, stop_a_run
from test_older_windows import THIRD_EXPORT
from test_retention import is_due, kept, kept_template, reason
from test_retention_ended import DECLARED, take_the_result_away
from test_windows_after_ended_cycles import ONLY_FIRST, delete_the_export, lock_the_fourth

__all__ = ["kept", "kept_template"]  # fixtures

# Exports of cycle 1. Each lacks other matches of its window, so each gives other counts.
FULL = (*HISTORY, LATE, *WINDOW, *AFTER)
TWO_LESS = (*HISTORY, LATE, WINDOW[0], *WINDOW[3:], *AFTER)
FOUR_LESS = (*HISTORY, LATE, *WINDOW[:5], *WINDOW[9:], *AFTER)
AFTER_IT = LATER + timedelta(days=3)
LAST_CLOCK = LATER + timedelta(days=5)
COUNTS = re.compile(
    r"The window of cycle 01 since its export: (\d+) of its matches no longer count and (\d+) "
)
NOT_COMPARED = "The window of the previous cycle was not compared"
MADE_LATER = "each export that it could be compared with was made after the one of this report"


def window_of_first(path: Path) -> set[str]:
    """The matches of window 1 in an export, read without the package."""
    with path.open(newline="") as rows:
        return {
            row["match_id"]
            for row in csv.DictReader(rows)
            if "2027-03-02" <= row["played_on"] <= str(STOP)
        }


def export(place: ScorePlace, rows: tuple[dict[str, str], ...], *, later: bool) -> set[str]:
    place.write_export(rows, exported_at=AFTER_IT if later else DUE)
    return window_of_first(place.data / "matches.csv")


def clock(*, later: bool) -> FakeClock:
    return FakeClock((AFTER_IT if later else DUE) + timedelta(hours=1))


def deviation(
    place: ScorePlace,
    number: int,
    rows: tuple[dict[str, str], ...],
    *,
    later: bool = False,
    public: bool = True,
) -> set[str]:
    """Run a deviation of cycle 1, and give the matches of the window that it read."""
    found = export(place, rows, later=later)
    scored = place.score(deviation=f"Try {number}.", clock=clock(later=later))
    if public:
        name = f"cycles/01/deviation-{number}"
        place.merge({f"{name}/report.md": place.report(scored.commit, folder=name)}, pull=False)
    return found


def result(place: ScorePlace, *, later: bool = False) -> set[str]:
    found = export(place, FULL, later=later)
    place.score(clock=clock(later=later))
    git(place.repo, "push", "-q", "origin", BRANCH)
    return found


def prepare(place: ScorePlace, state: str) -> set[str] | None:
    """Bring cycle 1 into this state. Gives the matches that the next report counts against."""
    if state == "a result":
        return result(place)
    if state == "a result, then a public deviation":
        base = result(place)
        deviation(place, 1, TWO_LESS)
        return base
    if state == "a later result":
        result(place, later=True)
        return None
    if state in ("a killed run", "a later killed run"):
        later = state == "a later killed run"
        base = export(place, FULL, later=later)
        if later:
            with pytest.MonkeyPatch.context() as patch:
                patch.setattr("score_repo.NOW", AFTER_IT + timedelta(hours=1))
                stop_a_run(place, "build_cycle_data", KeyboardInterrupt())
        else:
            stop_a_run(place, "build_cycle_data", KeyboardInterrupt())
        place.merge(ended(1, REASON), pull=False)
        return None if later else base
    place.merge(ended(1, REASON), pull=False)
    if state == "all public ones later":
        # The first run read an older export, and no public report is made from that.
        deviation(place, 1, FULL, public=False)
        deviation(place, 2, TWO_LESS, later=True)
        return None
    first = deviation(place, 1, TWO_LESS)
    if state == "one public":
        return first
    if state == "the last one gone":
        delete_the_export(place, 1)
        return None
    last = deviation(
        place,
        2,
        FOUR_LESS,
        later=state == "the last one later",
        public=state != "the last one private",
    )
    return last if state == "two public" else first


@pytest.mark.parametrize(
    "state",
    [
        "a result",
        "a result, then a public deviation",
        "a later result",
        "a killed run",
        "a later killed run",
        "one public",
        "two public",
        "the last one private",
        "the last one later",
        "the last one gone",
        "all public ones later",
    ],
)
def test_the_counts_are_those_of_the_files(state: str, scoring: ScorePlace) -> None:
    base = prepare(scoring, state)
    add_third_lock(scoring)
    now = window_of_first(scoring.data / "matches.csv")
    scored = scoring.score(2, clock=FakeClock(LAST_CLOCK))
    text = scoring.report(scored.commit, folder="cycles/02")
    if base is None:
        assert not COUNTS.search(text)
        assert NOT_COMPARED in text
        assert (MADE_LATER in text) == ("later" in state)
        return
    assert NOT_COMPARED not in text
    [(gone, new)] = COUNTS.findall(text)
    assert (int(gone), int(new)) == (len(base - now), len(now - base))


def test_a_deviation_that_runs_again_after_a_newer_report_of_the_first(
    scoring: ScorePlace,
) -> None:
    scoring.merge(ended(1, REASON), pull=False)
    base = deviation(scoring, 1, TWO_LESS)
    add_third_lock(scoring)
    files = {path: path.read_bytes() for path in scoring.data.iterdir() if path.is_file()}
    now = window_of_first(scoring.data / "matches.csv")
    scoring.score(2, clock=FakeClock(LATER + timedelta(hours=1)))
    git(scoring.repo, "push", "-q", "origin", "score/cycle-02")
    deviation(scoring, 2, FOUR_LESS, later=True)
    for path, data in files.items():
        path.write_bytes(data)
    again = scoring.score(2, clock=FakeClock(LAST_CLOCK), deviation="Once more.")
    [found] = COUNTS.findall(scoring.report(again.commit, folder="cycles/02/deviation-1"))
    assert tuple(map(int, found)) == (len(base - now), len(now - base))


@pytest.mark.parametrize("first_is_gone", [False, True])
def test_a_later_export_does_not_stand_for_one_that_is_gone(
    first_is_gone: bool, scoring: ScorePlace
) -> None:
    """Cycle 2 ended after a run on an export that was made after that of cycle 3."""
    scoring.write_export((*FULL, ONLY_FIRST))
    scoring.score()
    git(scoring.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(scoring)
    made = THIRD_EXPORT + timedelta(days=2)
    window = (SECOND_LOCK + timedelta(days=1), SECOND_STOP)
    scoring.write_export((*HISTORY, LATE, *WINDOW[1:], *AFTER), window=window, exported_at=made)
    scoring.fail_locked(2, clock=FakeClock(made + timedelta(hours=1)))
    scoring.merge(ended(2, REASON), pull=False)
    if first_is_gone:
        delete_the_export(scoring, 1)
    lock_the_fourth(scoring)
    scored = scoring.score(3, clock=FakeClock(made + timedelta(days=1)))
    text = scoring.report(scored.commit, folder="cycles/03")
    assert "since the export of cycle 02" not in text
    assert "The window of cycle 02 since" not in text
    assert ("The window of cycle 01 since its export" in text) != first_is_gone


# How long the exports stay.

EXPORTS = [an_export(number) for number in (30, 31, 32)]


def test_the_exports_of_all_public_deviations_stay_for_the_next_cycle(kept: Kept) -> None:
    """Nobody knows yet when the next export is made, and so which of them it needs."""
    take_the_result_away(kept)
    shutil.rmtree(kept.store.run_folder(1, 1))
    for number, one in enumerate(EXPORTS, start=1):
        kept.run(1, one, DECLARED, kind="deviation", reason="Try.", deviation_number=number)
    kept.publish(ended(1, REASON), DECLARED)
    for number in (1, 2):
        kept.report(1, DECLARED, f"deviation-{number}/report.md")
    after = DECLARED + timedelta(days=DAYS_AFTER_REPORT + 1)
    for one in EXPORTS[:2]:
        assert "cycle 2 uses it and has no report on main" in reason(kept, one, after)
    assert is_due(kept, EXPORTS[2], after)
