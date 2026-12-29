# SPDX-License-Identifier: AGPL-3.0-or-later
"""The plan that a lock replaced by the standard plan, and the lock in the place of a late one."""

import json
import os
from dataclasses import asdict, replace
from datetime import date, timedelta

import pytest
from open_engine import Config

from conftest import git
from cycle_ends import activity, ended, with_plan
from lock_repo import FIRST_LOCK, FakeClock, Place, at
from open_evaluation import engine_caps, lock
from open_evaluation.lock import LockError
from open_evaluation.records import read_export
from open_evaluation.release import EngineRecord, Release, read_release
from open_evaluation.retention import DAYS_AFTER_REPORT, read_retention
from open_evaluation.window import Stop
from proposal import release_text
from score_repo import HISTORY, WINDOW, ScorePlace
from test_cycle_plan import PARAMETERS

SECOND = FIRST_LOCK + timedelta(weeks=1)
LATE_FIRST = activity({1: FIRST_LOCK})
VALUES = {"k_min": 0.05}


# The export of the fitted value of a plan that the standard plan replaced.


@pytest.fixture
def fitted(place: Place, no_flush: None) -> tuple[ScorePlace, str]:
    """Cycle 1 locked with the standard plan, in place of a stale one with a fitted value."""
    found = ScorePlace(place.folder)
    found.write_data(*HISTORY[:10])
    export = read_export(found.data)
    found.store.keep_export(export)
    moment = at(date(2027, 2, 22)).timestamp()
    for path in found.store.export_folder(export.data_version).iterdir():
        os.utime(path, (moment, moment))
    value = {"name": "k_min", "value": 0.05, "cutoff": "2027-02-22"}
    value["data_version"] = export.data_version
    with_plan(found, 1, rule="parameter-set", candidate=PARAMETERS, fitted_value=value)
    found.write_data(*HISTORY)
    assert found.lock(1).record.standard_plan_reason == "stale_plan"
    found.write_data(*HISTORY, *WINDOW[:4])
    found.write_run(SECOND, None)
    return found, export.data_version


def is_due(place: ScorePlace, version: str, day: date) -> bool:
    _, found = read_retention(place.records, place.repo, clock=lambda: at(day, 12))
    return version in {one.data_version for one in found.due}


def test_it_stays_while_that_lock_is_the_newest(fitted: tuple[ScorePlace, str]) -> None:
    place, version = fitted
    assert not is_due(place, version, SECOND)
    place.merge_lock(1)
    assert not is_due(place, version, SECOND)


def test_it_stays_once_that_lock_is_declared_late(
    fitted: tuple[ScorePlace, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    place, version = fitted
    place.merge_lock(1)
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{SECOND}T12:00:00+00:00")
    place.merge(ended(1))
    assert not is_due(place, version, SECOND + timedelta(days=DAYS_AFTER_REPORT))


def test_it_goes_once_the_next_cycle_is_locked(fitted: tuple[ScorePlace, str]) -> None:
    place, version = fitted
    place.merge_lock(1)
    place.merge(ended(1, "It cannot finish."))
    place.write_data(*HISTORY, *WINDOW[:6])
    second = SECOND + timedelta(weeks=1)
    place.write_run(second, Stop(date(2027, 3, 5), True, second, "a" * 12))
    place.lock(2, FakeClock(at(second)))
    place.merge_lock(2)
    assert is_due(place, version, second)


def test_a_file_that_was_no_plan_never_stops_the_command(place: Place, no_flush: None) -> None:
    """Without plan.md there was no plan, so nobody has to be able to read cycle.json."""
    found = ScorePlace(place.folder)
    found.write_data(*HISTORY)
    found.merge({"cycles/01/cycle.json": "no JSON"})
    assert found.lock(1).record.standard_plan_reason == "no_plan_merged"
    found.merge_lock(1)
    found.write_data(*HISTORY, *WINDOW[:4])
    found.write_run(SECOND, None)
    read_retention(found.records, found.repo, clock=lambda: at(SECOND, 12))


def test_the_guide_says_where_the_replaced_plan_is(place: Place) -> None:
    """cycles/README.md names these two places."""
    with_plan(place, 1, rule="parameter-set", candidate=PARAMETERS)
    place.lock(1)
    place.merge(ended(1))
    with_plan(place, 2, rule="parameter-set", candidate=PARAMETERS)
    place.lock(2, FakeClock(at(SECOND)), lock_times=LATE_FIRST)

    def standard(where: str) -> bool:
        return json.loads(git(place.repo, "show", f"{where}/cycle.json"))["standard_plan"]

    assert [standard(f"cycle-01-lock~{back}:cycles/01") for back in (1, 2)] == [True, False]


# A plan of the late cycle that a new release made stale.


@pytest.fixture
def release(place: Place) -> Release:
    return read_release(place.repo / "release.json")


def candidate(built_on: Release) -> dict[str, object]:
    cfg = Config.from_dict(
        {**Config.published(built_on.parameter_set).to_dict(), "params_version": None, **VALUES}
    )
    return {
        "kind": "parameters",
        "parameter_set": built_on.parameter_set,
        "parameters": VALUES,
        "parameter_fingerprint": cfg.parameter_fingerprint(),
        "built_on": asdict(built_on),
    }


def move_release(place: Place, new: Release, monkeypatch: pytest.MonkeyPatch) -> None:
    """Merge another release, which the installed engine is then taken for."""
    place.merge({"release.json": release_text(new)})
    record = EngineRecord(new, "2" * 64)
    monkeypatch.setattr(lock, "check_engine_against", lambda *args: record)


def late_with(place: Place, plan: dict[str, object]) -> None:
    """Lock cycle 1 too late with this candidate, which is not stale."""
    with_plan(place, 1, rule="parameter-set", candidate=plan)
    assert place.lock(1).record.standard_plan_reason is None
    place.merge(ended(1))


def test_a_plan_that_became_stale_has_to_be_brought_up_to_date(
    place: Place, release: Release, monkeypatch: pytest.MonkeyPatch
) -> None:
    late_with(place, candidate(release))
    new = replace(release, engine_version="9.0.0")
    caps = engine_caps.CAPS_BY_RELEASE | {"9.0.0": engine_caps.caps_of(release.engine_version)}
    monkeypatch.setattr(engine_caps, "CAPS_BY_RELEASE", caps)
    move_release(place, new, monkeypatch)
    with_plan(place, 2, rule="parameter-set", candidate=candidate(release))
    before = place.state()
    fingerprint = candidate(new)["parameter_fingerprint"]
    with pytest.raises(LockError, match=f"built_on.*{fingerprint}"):
        place.lock(2, FakeClock(at(SECOND)), lock_times=LATE_FIRST)
    assert place.state() == before
    with_plan(place, 2, rule="parameter-set", candidate=candidate(new))
    found = place.lock(2, FakeClock(at(SECOND)), lock_times=LATE_FIRST).record
    assert (found.rule, found.standard_plan_reason) == ("parameter-set", None)


def test_the_standard_plan_locks_when_the_release_has_the_candidates_values(
    place: Place, release: Release, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Then no plan with these values is valid any more, and a refusal would have no way out."""
    plan = candidate(release)
    late_with(place, plan)
    values = str(plan["parameter_fingerprint"])
    new = replace(release, parameter_set="v2", parameter_fingerprint=values)
    move_release(place, new, monkeypatch)
    with_plan(place, 2, rule="parameter-set", candidate=plan)
    found = place.lock(2, FakeClock(at(SECOND)), lock_times=LATE_FIRST).record
    assert found.standard_plan_reason == "stale_plan"


def test_an_ordinary_lock_still_replaces_a_stale_plan(
    place: Place, release: Release, monkeypatch: pytest.MonkeyPatch
) -> None:
    move_release(place, replace(release, engine_version="9.0.0"), monkeypatch)
    with_plan(place, 1, rule="parameter-set", candidate=candidate(release))
    assert place.lock(1).record.standard_plan_reason == "stale_plan"
