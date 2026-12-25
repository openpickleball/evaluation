# SPDX-License-Identifier: AGPL-3.0-or-later
"""The first run on a deleted export can show that another one of the same day is newer."""

from datetime import date, datetime, timedelta

import pytest

from conftest import git
from cycle_ends import ended
from lock_repo import FakeClock, at
from notes_repo import monitor
from retention_repo import run_command
from score_repo import (
    AFTER,
    DUE,
    HISTORY,
    LATE,
    LATER,
    WINDOW,
    ScorePlace,
    add_third_lock,
    after_the_stop,
)
from test_base_of_each_window import DAYS, OF_2, all_windows, counted, expected
from test_ended_cycles_scored import REASON
from test_times_of_deleted_exports import export_of_third, third_text, version

FIRST = (*HISTORY, LATE, WINDOW[0], *WINDOW[3:], *AFTER)
LAST = (*HISTORY, LATE, *WINDOW[:5], *WINDOW[9:], *AFTER, after_the_stop(700))


def merge(place: ScorePlace, files: dict[str, str], moment: datetime) -> None:
    """Merge at this time, because delete-exports counts the days from it."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GIT_COMMITTER_DATE", moment.isoformat())
        place.merge(files, pull=False)


def test_an_export_that_was_made_after_the_first_run_on_it_stands_for_a_deleted_one(
    scoring: ScorePlace,
) -> None:
    """The record of the deletion has only the day, which is that of the other export too."""
    merge(scoring, ended(1, REASON), DUE)
    last_made = LATER + timedelta(seconds=1)
    runs = ((1, FIRST, DUE), (2, LAST, last_made))
    for number, rows, made in runs:
        scoring.write_export(rows, exported_at=made)
        clock = FakeClock(made + timedelta(minutes=30))
        scored = scoring.score(deviation=f"Try {number}.", clock=clock)
        folder = f"cycles/01/deviation-{number}"
        text = scoring.report(scored.commit, folder=folder)
        merge(scoring, {f"{folder}/report.md": text}, made + timedelta(hours=1))
    deleted = version(scoring)
    add_third_lock(scoring)
    second_made = LATER + timedelta(hours=2)
    scoring.write_export(OF_2, window=DAYS[2], exported_at=second_made)
    second = all_windows(scoring)
    scoring.fail_locked(2, clock=FakeClock(second_made + timedelta(hours=1)))
    merge(scoring, ended(2, REASON), second_made + timedelta(days=1))
    monitor(scoring, cycle=2)
    now = export_of_third(scoring)

    scoring.to_main()
    git(scoring.repo, "fetch", "-q", "--tags", "origin")
    day = date(2027, 8, 30)
    assert run_command(scoring, day, "--delete") == 0
    [record] = scoring.store.deletions(deleted)
    assert record.first_day == last_made.date() == second_made.date()
    assert version(scoring, 2) in scoring.store.exports()

    scoring.to_tag(3)
    text = third_text(scoring, at(day, hour=13))
    assert counted(text) == expected(now, {1: (2, second), 2: (2, second)})
    assert (
        "The changes to the window of cycle 01 between the export of cycle 01 and that of cycle "
        "02 were not compared, because the first is not there or cannot be read." in text
    )
