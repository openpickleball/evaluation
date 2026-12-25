# SPDX-License-Identifier: AGPL-3.0-or-later
"""A lock and the one before it: what GitHub shows, and what takes the place of a late lock."""

import re
import threading
import time
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta

import pytest

from conftest import git
from cycle_ends import (
    LATE_REASON,
    activity,
    elsewhere,
    ended,
    must_not_ask,
    silent,
    with_plan,
)
from lock_repo import FIRST_LOCK, FakeClock, Place, at
from open_evaluation import lock
from open_evaluation.cli import main
from open_evaluation.lock import LockError
from open_evaluation.lock_times import LockTimes, ask_github
from open_evaluation.window import Stop
from score_repo import AFTER, HISTORY, LATE, SECOND_LOCK, STOP, WINDOW, ScorePlace
from test_cycle_plan import IN_REPOSITORY, PARAMETERS

SECOND = FIRST_LOCK + timedelta(weeks=1)
THIRD_MONDAY = SECOND_LOCK + timedelta(weeks=1)
LATE_FIRST = activity({1: FIRST_LOCK})


def refused(place: Place, match: str, cycle: int, day: date, **options: object) -> None:
    """The lock is refused, and it leaves everything as it was."""
    before = place.state()
    with pytest.raises(LockError, match=match):
        place.lock(cycle, FakeClock(at(day)), **options)
    assert place.state() == before


@pytest.fixture
def counted(place: Place) -> Place:
    """Cycle 1 is locked, and the count of the next Monday set its stopping date."""
    place.lock(1)
    place.write_run(SECOND, Stop(date(2027, 3, 5), True, SECOND, "a" * 12))
    return place


# The lock before is not declared late.


def test_a_lock_goes_on_when_the_one_before_was_in_time(counted: Place) -> None:
    asked = []

    def ask(address: str | None, ref: str, commit: str) -> datetime:
        asked.append((address, ref, commit))
        return at(FIRST_LOCK, 9, 59)

    tag = git(counted.origin, "rev-parse", "refs/tags/cycle-01-lock").strip()
    assert counted.lock(2, FakeClock(at(SECOND)), lock_times=ask).record.cycle == 2
    assert asked == [(str(counted.origin), "refs/heads/lock/cycle-01", tag)]


def test_the_first_lock_asks_nothing(place: Place) -> None:
    assert place.lock(1, lock_times=must_not_ask).record.cycle == 1


@pytest.mark.parametrize(
    ("ask", "words"),
    [(LATE_FIRST, "2027-03-01 10:00:00 UTC"), (elsewhere, "first created at another commit")],
)
def test_a_late_lock_that_nobody_declared_is_refused(
    ask: LockTimes, words: str, counted: Place
) -> None:
    refused(counted, f"{words}.*never counts.*ended.json", 2, SECOND, lock_times=ask)


def test_a_lock_is_refused_while_nothing_shows_the_time_of_the_one_before(counted: Place) -> None:
    refused(counted, "nothing shows.*cycle 1.*no answer", 2, SECOND, lock_times=silent)


def test_a_lock_waits_a_few_seconds_for_the_answer_and_no_longer(
    counted: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = threading.Event()

    def slow(address: str | None, ref: str, commit: str) -> datetime:
        done.wait(60)
        return at(FIRST_LOCK)

    assert 1 <= lock._WAIT <= 10
    monkeypatch.setattr(lock, "_WAIT", 0.2)
    started = time.monotonic()
    refused(counted, "no answer within 0.2 seconds", 2, SECOND, lock_times=slow)
    assert time.monotonic() - started < 30
    done.set()


def test_it_asks_before_it_reads_the_export(counted: Place) -> None:
    (counted.data / "matches.csv").unlink()
    refused(counted, "never counts", 2, SECOND, lock_times=LATE_FIRST)


def test_an_origin_that_is_not_on_github_gives_a_warning_only(
    counted: Place, capsys: pytest.CaptureFixture[str]
) -> None:
    # The remote is a folder, so the real question ends before the network.
    assert counted.lock(2, FakeClock(at(SECOND)), lock_times=ask_github).record.cycle == 2
    out = capsys.readouterr().out
    assert "WARNING: nothing shows that the lock of cycle 1" in out
    assert "not on github.com" in out


def test_a_cycle_that_ended_for_another_reason_is_not_asked_about(counted: Place) -> None:
    """So a cycle whose time GitHub never shows has a way out. It needs its count as always."""
    counted.merge(ended(1, "GitHub does not show when it was published."))
    locked = counted.lock(2, FakeClock(at(SECOND)), lock_times=must_not_ask).record
    assert locked.previous == Stop(date(2027, 3, 5), True, SECOND, "a" * 12)


def test_a_cycle_that_ended_for_another_reason_still_needs_its_count(place: Place) -> None:
    place.lock(1)
    place.merge(ended(1, "GitHub does not show when it was published."))
    refused(place, "has no count of", 2, SECOND, lock_times=must_not_ask)


# The lock before is declared late.


@pytest.mark.parametrize("ask", [activity({2: SECOND_LOCK}), elsewhere])
def test_the_next_lock_keeps_the_stop_of_the_last_cycle_that_counts(
    ask: LockTimes, scoring: ScorePlace
) -> None:
    place = scoring
    place.to_main()
    place.write_data(*HISTORY, LATE, *WINDOW, *AFTER[:10])
    place.merge(ended(2))
    # It is late by the stop that it keeps, and nobody made a count of cycle 2.
    refused(place, "this lock is late", 3, THIRD_MONDAY, lock_times=ask)
    given = {"late_reason": LATE_REASON, "lock_times": ask}
    locked = place.lock(3, FakeClock(at(THIRD_MONDAY)), **given).record
    assert locked.previous == Stop(STOP, True, SECOND_LOCK, "a" * 12)
    assert locked.late_reason == LATE_REASON


def test_a_count_of_the_late_cycle_changes_nothing(scoring: ScorePlace) -> None:
    place = scoring
    place.to_main()
    place.write_data(*HISTORY, LATE, *WINDOW, *AFTER[:10])
    place.write_run(THIRD_MONDAY, Stop(date(2027, 3, 19), True, THIRD_MONDAY, "b" * 12), cycle=2)
    place.merge(ended(2))
    given = {"late_reason": LATE_REASON, "lock_times": activity({2: SECOND_LOCK})}
    locked = place.lock(3, FakeClock(at(THIRD_MONDAY)), **given).record
    assert locked.previous == Stop(STOP, True, SECOND_LOCK, "a" * 12)


@pytest.mark.parametrize(
    ("ask", "words"),
    [
        (activity({}), "was in time"),
        (silent, "nothing shows it.*no answer"),
        (ask_github, "nothing shows it.*not on github.com"),
    ],
)
def test_a_declaration_that_github_does_not_show_is_refused(
    ask: LockTimes, words: str, counted: Place
) -> None:
    counted.merge(ended(1))
    refused(counted, words, 2, SECOND, lock_times=ask)


@pytest.mark.parametrize("late", [1, 2])
def test_late_locks_from_the_first_cycle_on(late: int, place: Place) -> None:
    mondays = [FIRST_LOCK + timedelta(weeks=week) for week in range(late + 1)]
    ask = activity(dict(enumerate(mondays[:-1], start=1)))
    with_plan(place, 1)
    for cycle, monday in enumerate(mondays, start=1):
        if cycle > 1:
            place.merge(ended(cycle - 1))
            with_plan(place, cycle)
        found = place.lock(cycle, FakeClock(at(monday)), lock_times=ask).record
        # No cycle before it counts, so there is no stop and nothing is late.
        assert found.previous is None and found.late_reason is None
        assert found.standard_plan_reason is None


# The plan of the lock that takes its place.


def test_it_waits_for_the_plan_of_the_late_cycle(place: Place) -> None:
    with_plan(place, 1)
    place.lock(1)
    place.merge(ended(1))
    refused(place, "with the same plan", 2, SECOND, lock_times=LATE_FIRST)
    with_plan(place, 2, reason="Another one.")
    refused(place, "only in cycle and", 2, SECOND, lock_times=LATE_FIRST)
    with_plan(place, 2)
    assert place.lock(2, FakeClock(at(SECOND)), lock_times=LATE_FIRST).record.cycle == 2


def test_a_plan_that_was_too_old_to_lock_is_waited_for_too(place: Place) -> None:
    """The lock put the standard plan over it, and the same plan can be built anew."""
    plan = {"rule": "parameter-set", "candidate": PARAMETERS, "reason": None}
    with_plan(place, 1, **plan)
    assert place.lock(1).record.standard_plan_reason == "stale_plan"
    place.merge(ended(1))
    refused(place, "with the same plan", 2, SECOND, lock_times=LATE_FIRST)
    with_plan(place, 2, **plan)
    found = place.lock(2, FakeClock(at(SECOND)), lock_times=LATE_FIRST).record
    assert found.standard_plan_reason == "stale_plan"


def test_a_late_cycle_without_a_plan_is_replaced_without_one(place: Place) -> None:
    place.lock(1)
    place.merge(ended(1))
    with_plan(place, 2)
    refused(place, "had no merged plan", 2, SECOND, lock_times=LATE_FIRST)
    place.merge({"cycles/02/plan.md": None, "cycles/02/cycle.json": None})
    found = place.lock(2, FakeClock(at(SECOND)), lock_times=LATE_FIRST).record
    assert found.standard_plan_reason == "no_plan_merged"


NEW_RELEASE = {"built_on": PARAMETERS["built_on"] | {"engine_version": "9.0.0"}}


@pytest.mark.parametrize(
    ("candidate", "changes", "same"),
    [
        (IN_REPOSITORY, {}, True),
        (IN_REPOSITORY, NEW_RELEASE, True),
        (IN_REPOSITORY, {"package_version": "0.2.0", "package_sha256": "7" * 64}, True),
        (IN_REPOSITORY, {"setting": {"w": 0.5}}, False),
        (IN_REPOSITORY, {"name": "another"}, False),
        (PARAMETERS, NEW_RELEASE | {"parameter_fingerprint": "e" * 16}, True),
        # The same release gives the same values the same fingerprint.
        (PARAMETERS, {"parameter_fingerprint": "e" * 16}, False),
        (PARAMETERS, NEW_RELEASE | {"parameters": {"k_min": 0.06}}, False),
        (PARAMETERS, {"parameter_set": "v2"}, False),
    ],
)
def test_only_what_names_the_release_and_the_code_can_differ(
    candidate: Mapping[str, object], changes: Mapping[str, object], same: bool, place: Place
) -> None:
    rule = "feature" if candidate is IN_REPOSITORY else "parameter-set"
    with_plan(place, 1, rule=rule, candidate=candidate)
    first = place.lock(1).record
    assert first.standard_plan_reason == "stale_plan"  # these candidates are of no real release
    place.merge(ended(1))
    with_plan(place, 2, rule=rule, candidate=candidate | changes)
    if same:
        assert place.lock(2, FakeClock(at(SECOND)), lock_times=LATE_FIRST).record.cycle == 2
    else:
        refused(place, "only in cycle and", 2, SECOND, lock_times=LATE_FIRST)


@pytest.mark.parametrize("change", [{"rule": "feature"}, {"fitted_value": {"name": "k_min"}}])
def test_the_rule_and_the_fitted_value_stay(change: Mapping[str, object], place: Place) -> None:
    fitted = {"name": "k_min", "value": 0.05, "data_version": "0" * 12, "cutoff": "2027-02-22"}
    plan = {"rule": "parameter-set", "candidate": PARAMETERS, "fitted_value": fitted}
    with_plan(place, 1, **plan)
    place.lock(1)
    place.merge(ended(1))
    with_plan(place, 2, **(plan | change))
    refused(place, "only in cycle and", 2, SECOND, lock_times=LATE_FIRST)


# What the command says after its own push.


@pytest.fixture
def lock_command(
    place: Place, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> Callable[[LockTimes], str]:
    """Lock cycle 1 with the command, which has to end well, and give what it prints."""
    real: Callable[..., object] = lock.run_lock

    def run(ask: LockTimes) -> str:
        clock = FakeClock(at(FIRST_LOCK))
        monkeypatch.setattr(lock, "run_lock", lambda *a, **given: real(*a, **given, clock=clock))
        monkeypatch.setattr(lock, "ask_github", ask)
        folders = ["--repo", place.repo, "--data", place.data, "--records", place.records]
        assert main(["lock", *map(str, folders), "--cycle", "1"]) == 0
        return capsys.readouterr().out

    return run


@pytest.mark.parametrize(
    ("ask", "words"),
    [
        (activity({}), "published at 2026-01-05 09:00:00 UTC, which is in time"),
        (LATE_FIRST, "2027-03-01 10:00:00 UTC.*never counts.*ended.json"),
        (elsewhere, "first created at another commit.*never counts.*ended.json"),
        (silent, "WARNING: nothing shows yet.*no answer"),
        (ask_github, "WARNING: nothing shows yet.*not on github.com"),
    ],
)
def test_the_command_says_what_github_shows_of_its_own_lock(
    ask: LockTimes, words: str, lock_command: Callable[[LockTimes], str], place: Place
) -> None:
    out = lock_command(ask)
    assert "Cycle 1 is locked." in out
    [line] = [one for one in out.splitlines() if "GitHub" in one or "github.com" in one]
    assert re.search(words, line)
    assert "refs/tags/cycle-01-lock" in git(place.origin, "for-each-ref")
