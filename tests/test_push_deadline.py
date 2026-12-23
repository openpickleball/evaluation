# SPDX-License-Identifier: AGPL-3.0-or-later
"""A push of a lock ends before the session does, and never waits for a person."""

import os
import signal
import time
from datetime import UTC, datetime, timedelta, timezone

import pytest

from lock_repo import FIRST_LOCK, FakeClock, Place, at
from open_evaluation import clock
from open_evaluation.lock import LockError

LAST_SECOND = at(FIRST_LOCK, 9, 59) + timedelta(seconds=59)


class Stopped(BaseException):
    """Stands for Ctrl-C: nothing in the package catches it."""


class LateClock(FakeClock):
    """Has one second left at the check before the push, and measures from there."""

    def __init__(self) -> None:
        super().__init__(at(FIRST_LOCK), on_call=3, action=self.start, then=LAST_SECOND)

    def start(self) -> None:
        self.began = time.monotonic()

    def elapsed(self) -> float:
        return time.monotonic() - self.began


def add_hook(place: Place, name: str, script: str) -> None:
    """Add a hook to the remote, which is a folder of this test."""
    place.assert_local()
    hook = place.origin / "hooks" / name
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\n{script}\n")
    hook.chmod(0o755)


def test_a_push_that_is_not_done_at_the_end_of_the_session_is_stopped(place: Place) -> None:
    add_hook(place, "pre-receive", "sleep 5")
    late, before = LateClock(), place.state()["remote"]
    with pytest.raises(LockError, match="origin does not show the lock.*Run lock again"):
        place.lock(clock=late)
    assert 0.9 < late.elapsed() < 4
    assert place.state()["remote"] == before
    assert len(place.store.pending(1)) == 1


def test_a_push_that_landed_before_it_was_stopped_is_finished(place: Place) -> None:
    add_hook(place, "post-receive", "sleep 5")
    late = LateClock()
    locked = place.lock(clock=late)
    assert late.elapsed() < 4
    assert f"{locked.commit} commit\trefs/tags/cycle-01-lock" in place.state()["remote"]
    assert place.store.pending(1) == []


def test_a_push_has_no_terminal_to_ask_on(place: Place) -> None:
    seen = place.folder / "session"
    add_hook(place, "pre-receive", f"ps -o sid=,tty= -p $$ > '{seen}'")
    place.lock()
    session, terminal = seen.read_text().split()
    assert int(session) != os.getsid(0)
    assert terminal == "?"


def test_a_push_does_not_outlive_a_lock_that_is_interrupted(place: Place) -> None:
    def stop(*_: object) -> None:
        raise Stopped

    add_hook(place, "pre-receive", f"kill -USR1 {os.getpid()}\nsleep 1")
    before = place.state()["remote"]
    old = signal.signal(signal.SIGUSR1, stop)
    try:
        with pytest.raises(Stopped):
            place.lock()
    finally:
        signal.signal(signal.SIGUSR1, old)
    time.sleep(1.5)
    assert place.state()["remote"] == before


@pytest.mark.parametrize(
    ("now", "left"),
    [
        (at(FIRST_LOCK, 0), 36000),
        (LAST_SECOND, 1),
        (LAST_SECOND + timedelta(milliseconds=750), 0.25),
        (at(FIRST_LOCK, 10), 0),
        (at(FIRST_LOCK, 10, 1), -60),
        (at(FIRST_LOCK, 9, 30).astimezone(timezone(timedelta(hours=-11))), 1800),
        (datetime(2027, 3, 1, 9, 59, 30, tzinfo=UTC), 30),
    ],
)
def test_the_seconds_left_run_to_ten_utc(now: datetime, left: float) -> None:
    assert clock.seconds_left(now) == left
