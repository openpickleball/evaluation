# SPDX-License-Identifier: AGPL-3.0-or-later
"""When an export was made is known from the record of its deletion, and never guessed."""

import hashlib
import re
from datetime import date, datetime, timedelta

import pytest

from conftest import git
from cycle_ends import ended
from lock_repo import FakeClock, at
from open_evaluation.records import Deletion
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
from test_base_of_each_window import OF_3, all_windows, counted, expected
from test_ended_cycles_scored import REASON
from test_older_windows import THIRD_EXPORT
from test_windows_after_ended_cycles import lock_the_fourth

# Cycle 1 is scored only after the export of cycle 2 was made.
LATE_RUN = LATER + timedelta(days=1)
OF_1 = (*HISTORY, LATE, *WINDOW, *AFTER, after_the_stop(700))
SHORT = (*HISTORY, LATE, WINDOW[0], *WINDOW[3:], *AFTER)
NEWER = LATER + timedelta(days=3)
FIRST_NOT_COMPARED = (
    "The window of cycle 01 was not compared, because the export that it would be compared with "
    "is not there or cannot be read."
)


def version(place: ScorePlace, cycle: int = 1) -> str:
    return list(place.runs(cycle).values())[-1].data_version


def delete(place: ScorePlace, data_version: str, made_on: date | None) -> None:
    """Delete an export as delete-exports does, or by hand and without a record."""
    names = place.store.exports()[data_version]
    folder = f"exports/{data_version}"
    files = tuple(f"{folder}/{one}" for one in (*sorted(names - {"matches.csv"}), "matches.csv"))
    if made_on is None:
        for one in files:
            (place.records / one).unlink()
        return
    digest = hashlib.sha256((place.records / files[-1]).read_bytes()).hexdigest()
    deleted_at = at(date(2027, 8, 2))
    place.store.delete_export(
        Deletion(data_version, digest, made_on, deleted_at, "after-report", files)
    )


FILES = ("report.md", "score.json")


def publish(place: ScorePlace, commit: str, cycle: int) -> None:
    git(place.repo, "push", "-q", "origin", f"refs/heads/score/cycle-{cycle:02d}")
    folder = f"cycles/{cycle:02d}"
    files = {f"{folder}/{one}": place.report(commit, one, folder) for one in FILES}
    place.merge(files, pull=False)


def score_first_late(place: ScorePlace) -> None:
    place.write_export(OF_1, exported_at=DUE)
    publish(place, place.score(clock=FakeClock(LATE_RUN)).commit, 1)


def export_of_third(place: ScorePlace) -> dict[int, set[str]]:
    lock_the_fourth(place)
    window = (date(2027, 3, 30), date(2027, 4, 9))
    place.write_export(OF_3, window=window, exported_at=THIRD_EXPORT)
    return all_windows(place)


def third_text(place: ScorePlace, clock: datetime = THIRD_EXPORT) -> str:
    return place.report(place.score(3, clock=FakeClock(clock)).commit, folder="cycles/03")


def test_a_late_run_on_a_deleted_export_does_not_make_it_newer(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every step is one that the commands allow."""
    # The reports come onto main in the days of the test, not on the day on which it runs.
    monkeypatch.setenv("GIT_COMMITTER_DATE", LATE_RUN.isoformat())
    score_first_late(scoring)
    add_third_lock(scoring)
    second = all_windows(scoring)
    scored = scoring.score(2, clock=FakeClock(LATE_RUN + timedelta(days=1)))
    publish(scoring, scored.commit, 2)
    now = export_of_third(scoring)
    first = version(scoring)
    scoring.to_main()
    git(scoring.repo, "fetch", "-q", "--tags", "origin")
    day = date(2027, 8, 2)
    assert run_command(scoring, day, "--delete") == 0
    assert first not in scoring.store.exports()
    assert version(scoring, 2) in scoring.store.exports()
    scoring.to_tag(3)
    text = third_text(scoring, at(day))
    assert counted(text) == expected(now, {1: (2, second), 2: (2, second)})
    assert "not compared" not in text


@pytest.mark.parametrize(
    ("made_on", "known"),
    [
        (DUE.date(), True),
        (LATER.date() - timedelta(days=1), True),
        # The order of two exports of one day is unknown.
        (LATER.date(), False),
        (LATER.date() + timedelta(days=1), False),
        (None, False),
    ],
    ids=["its day", "the day before", "the same day", "the day after", "no record"],
)
def test_only_an_export_of_a_later_day_is_newer(
    made_on: date | None, known: bool, scoring: ScorePlace
) -> None:
    score_first_late(scoring)
    add_third_lock(scoring)
    second = all_windows(scoring)
    scored = scoring.score(2, clock=FakeClock(LATE_RUN + timedelta(days=1)))
    publish(scoring, scored.commit, 2)
    now = export_of_third(scoring)
    delete(scoring, version(scoring), made_on)
    text = third_text(scoring)
    bases = {1: (2, second), 2: (2, second)} if known else {2: (2, second)}
    assert counted(text) == expected(now, bases)
    assert (FIRST_NOT_COMPARED in text) == (not known)


@pytest.mark.parametrize("recorded", [True, False])
def test_the_same_time_decides_what_stands_for_it(recorded: bool, scoring: ScorePlace) -> None:
    score_first_late(scoring)
    add_third_lock(scoring)
    second = all_windows(scoring)
    scoring.fail_locked(2, clock=FakeClock(LATE_RUN + timedelta(days=1)))
    scoring.merge(ended(2, REASON), pull=False)
    now = export_of_third(scoring)
    delete(scoring, version(scoring), DUE.date() if recorded else None)
    text = third_text(scoring)
    bases = {1: (2, second), 2: (2, second)} if recorded else {2: (2, second)}
    assert counted(text) == expected(now, bases)
    assert ("between the export of cycle 01 and that of cycle 02" in text) == recorded
    assert (FIRST_NOT_COMPARED in text) == (not recorded)


@pytest.mark.parametrize(
    ("made_on", "known"),
    [(NEWER.date(), True), (LATER.date(), False), (None, False)],
    ids=["later", "the same day", "no record"],
)
def test_a_deleted_export_of_a_later_day_than_the_scored_one_is_passed_by(
    made_on: date | None, known: bool, scoring: ScorePlace
) -> None:
    """The last public deviation of cycle 1 read an export made after that of cycle 2."""
    scoring.merge(ended(1, REASON), pull=False)
    bases = []
    for number, rows, made in ((1, SHORT, DUE), (2, OF_1, NEWER)):
        scoring.write_export(rows, exported_at=made)
        bases.append(all_windows(scoring))
        run = scoring.score(deviation="Try.", clock=FakeClock(made + timedelta(hours=1)))
        folder = f"cycles/01/deviation-{number}"
        text = scoring.report(run.commit, folder=folder)
        scoring.merge({f"{folder}/report.md": text}, pull=False)
    gone = version(scoring)
    add_third_lock(scoring)
    now = all_windows(scoring)
    delete(scoring, gone, made_on)
    scored = scoring.score(2, clock=FakeClock(NEWER + timedelta(days=1)))
    text = scoring.report(scored.commit, folder="cycles/02")
    assert counted(text) == expected(now, {1: (1, bases[0])} if known else {})
    assert bool(re.search("previous cycle was not compared", text)) == (not known)
