# SPDX-License-Identifier: AGPL-3.0-or-later
"""An export that is due while a cycle has the report of a deviation and no result yet.

The locked code failed once, and newer code made the deviation. All of it runs as in a real
session, on invented matches and with a local folder as the remote.
"""

from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FakeClock
from open_evaluation import retention
from open_evaluation.lock_correction import lock_in_force
from retention_repo import AT_SECOND_LOCK, LATER, SCORING, WEEKLY, Kept, run_command
from score_repo import (
    AFTER,
    HISTORY,
    LATE,
    NOW,
    WINDOW,
    ScorePlace,
    add_third_lock,
    after_the_stop,
    copy_scoring,
)
from score_repo import LATER as SECOND_DUE
from test_retention import cycle_two_is_over, kept, kept_template
from test_score_deviation import change_method

__all__ = ["kept", "kept_template"]  # fixtures

HISTORY_COST = "cannot count the history matches added or removed since the lock"
RESULT_COST = "score takes no other export for its result"
COUNT_COST = "the counts and the monitoring on it, which score does not need"
SECOND_SCORE = SECOND_DUE + timedelta(hours=1)


def merge_report(place: ScorePlace, branch: str, day: date) -> None:
    place.to_main()
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GIT_COMMITTER_DATE", f"{day}T18:00:00+00:00")
        git(place.repo, "merge", "-q", "--no-ff", "-m", "Merge", branch)
    git(place.repo, "push", "-q", "origin", "main")


@pytest.fixture(scope="session")
def open_template(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> ScorePlace:
    """Cycle 1 with a deviation on main and no result."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        place = copy_scoring(scoring_template, tmp_path_factory.mktemp("open"))
        # Not the export of any count or lock.
        place.write_export((*HISTORY, LATE, *WINDOW, *AFTER, after_the_stop(399)))
        place.fail_locked()
        change_method(place)
        place.score(deviation="The locked code cannot score it.")
        merge_report(place, "score/cycle-01-deviation-1", NOW.date())
    return place


@pytest.fixture(scope="session")
def second_template(
    open_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> ScorePlace:
    """The same with the result of cycle 2, so that no later report needs what cycle 1 used."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        place = copy_scoring(open_template, tmp_path_factory.mktemp("second"))
        add_third_lock(place)
        place.score(2, clock=FakeClock(SECOND_SCORE))
        merge_report(place, "score/cycle-02", SECOND_SCORE.date())
    return place


type Run = Callable[..., list[str]]


@pytest.fixture
def warnings(capsys: pytest.CaptureFixture[str]) -> Run:
    """Run the command, which has to end well, and give its warnings."""

    def run(place: ScorePlace | Kept, day: date, *more: str) -> list[str]:
        capsys.readouterr()
        assert run_command(place, day, *more) == 0
        lines = capsys.readouterr().out.splitlines()
        found = [line for line in lines if line.startswith("warning: ")]
        done = [line.startswith(("due: ", "deleted: ")) for line in lines]
        assert not found or lines.index(found[-1]) < done.index(True)
        return found

    return run


def lock_version(place: ScorePlace, cycle: int = 1) -> str:
    return lock_in_force(place.store, cycle).data_version


def scoring_version(place: ScorePlace) -> str:
    return place.runs()[1].data_version


FIRST_DAY = NOW.date() + timedelta(days=91)
SECOND_DAY = SECOND_SCORE.date() + timedelta(days=91)


def first(template: ScorePlace, folder: Path) -> ScorePlace:
    return copy_scoring(template, folder)


@pytest.mark.parametrize("more", [(), ("--delete",)])
def test_the_export_of_the_lock_is_not_due_without_a_warning(
    open_template: ScorePlace, tmp_path: Path, no_flush: None, warnings: Run, more: tuple[str, ...]
) -> None:
    place = first(open_template, tmp_path)
    version = lock_version(place)
    [warning] = warnings(place, FIRST_DAY, *more)
    assert f"cycle 1 has a report and no result yet, and it uses export {version}." in warning
    assert HISTORY_COST in warning and f"--keep {version} holds it" in warning
    assert RESULT_COST not in warning
    assert (version in place.store.exports()) == (not more)


@pytest.mark.parametrize("more", [(), ("--delete",)])
def test_the_scoring_export_is_not_due_without_a_warning(
    second_template: ScorePlace,
    tmp_path: Path,
    no_flush: None,
    warnings: Run,
    more: tuple[str, ...],
) -> None:
    place = first(second_template, tmp_path)
    lock, scoring, second = lock_version(place), scoring_version(place), lock_version(place, 2)
    found = {
        version: one
        for one in warnings(place, SECOND_DAY, *more)
        for version in (lock, scoring, second)
        if version in one
    }
    assert found.keys() == {lock, scoring, second}
    assert RESULT_COST in found[scoring] and HISTORY_COST not in found[scoring]
    assert HISTORY_COST in found[lock] and RESULT_COST not in found[lock]
    # A count of cycle 1 read it. It is the export of the lock of cycle 2 too, which has a result.
    assert COUNT_COST in found[second] and HISTORY_COST not in found[second]
    assert all("cycle 1 has a report and no result yet" in one for one in found.values())
    assert (scoring in place.store.exports()) == (not more)


def test_the_warning_comes_before_the_first_file_goes(
    open_template: ScorePlace, tmp_path: Path, no_flush: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    place = first(open_template, tmp_path)
    before = place.store.exports()
    seen = []

    def say(text: str) -> None:
        if text.startswith("warning: "):
            seen.append(place.store.exports())

    monkeypatch.setattr(retention, "say", say)
    assert run_command(place, FIRST_DAY, "--delete") == 0
    assert seen == [before]
    assert place.store.exports() != before


def test_keep_holds_it(
    second_template: ScorePlace, tmp_path: Path, no_flush: None, warnings: Run
) -> None:
    place = first(second_template, tmp_path)
    versions = [lock_version(place), scoring_version(place), lock_version(place, 2)]
    options = [text for version in versions for text in ("--keep", version)]
    assert warnings(place, SECOND_DAY, *options, "--delete") == []
    assert set(versions) <= place.store.exports().keys()


def test_nothing_is_said_once_the_result_is_there(
    open_template: ScorePlace, tmp_path: Path, no_flush: None, warnings: Run
) -> None:
    place = first(open_template, tmp_path)
    place.to_tag(1)
    place.score(clock=FakeClock(NOW + timedelta(hours=2)))
    merge_report(place, "score/cycle-01", NOW.date())
    version = lock_version(place)
    assert warnings(place, FIRST_DAY, "--delete") == []
    assert version not in place.store.exports()


def test_each_cycle_without_a_result_is_named_with_all_that_it_loses(
    kept: Kept, warnings: Run
) -> None:
    cycle_two_is_over(kept)
    found = warnings(kept, LATER)
    of_scoring = [one for one in found if SCORING.data_version in one]
    assert ["cycle 1 has" in one for one in of_scoring] == [True, False]
    assert RESULT_COST in of_scoring[0]
    assert "cannot compare the window of cycle 1 with it" in of_scoring[1]
    of_lock = [one for one in found if AT_SECOND_LOCK.data_version in one]
    assert COUNT_COST in of_lock[0] and "cycle 1 has" in of_lock[0]
    assert HISTORY_COST in of_lock[1] and "cycle 2 has" in of_lock[1]
    # A weekly export that nothing else uses costs no cycle anything.
    assert not any(WEEKLY.data_version in one for one in found)
