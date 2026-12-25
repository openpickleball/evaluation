# SPDX-License-Identifier: AGPL-3.0-or-later
"""The exports of a cycle that has the report of a deviation and no result yet.

The locked code failed once, and newer code made the deviation. All of it runs as in a real
session, on invented matches and with a local folder as the remote.
"""

from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FakeClock
from open_evaluation.lock_correction import lock_in_force
from retention_repo import Kept, run_command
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
from test_score_deviation import change_method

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
def test_the_export_of_the_lock_stays_without_a_result(
    open_template: ScorePlace, tmp_path: Path, no_flush: None, warnings: Run, more: tuple[str, ...]
) -> None:
    place = first(open_template, tmp_path)
    assert warnings(place, FIRST_DAY, *more) == []
    assert lock_version(place) in place.store.exports()


@pytest.mark.parametrize("more", [(), ("--delete",)])
def test_the_scoring_export_stays_without_a_result(
    second_template: ScorePlace,
    tmp_path: Path,
    no_flush: None,
    warnings: Run,
    more: tuple[str, ...],
) -> None:
    place = first(second_template, tmp_path)
    assert warnings(place, SECOND_DAY, *more) == []
    # A count of cycle 1 read the export of the lock of cycle 2 too, which has a result.
    held = {lock_version(place), scoring_version(place), lock_version(place, 2)}
    assert held <= place.store.exports().keys()


def test_nothing_of_a_cycle_without_a_result_goes(
    open_template: ScorePlace, tmp_path: Path, no_flush: None, capsys: pytest.CaptureFixture[str]
) -> None:
    place = first(open_template, tmp_path)
    before = place.state()["records"]
    capsys.readouterr()
    assert run_command(place, FIRST_DAY, "--delete") == 0
    assert place.state()["records"] == before
    assert "cycle 1 uses it and has no report of its result on main" in capsys.readouterr().out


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
