# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the tests of cycles without a result share: declarations, plans and GitHub's answers."""

import json
from collections.abc import Mapping
from datetime import date, datetime

from lock_repo import Place, at
from open_evaluation.lock_times import LockTimeError, LockTimes, UncountedLockError

LATE_REASON = "The lock of the Monday before was published too late."
PLAN = {
    "cycle": 1,
    "rule": "none",
    "candidate": None,
    "fitted_value": None,
    "standard_plan": False,
    "standard_plan_reason": None,
    "reason": "Nothing is ready.",
}


def ended(cycle: int, reason: str = "locked late") -> dict[str, str]:
    """The file that declares a cycle ended, by its name."""
    return {f"cycles/{cycle:02d}/ended.json": json.dumps({"cycle": cycle, "reason": reason})}


def activity(late: Mapping[int, date]) -> LockTimes:
    """GitHub's log, in which these cycles locked at 10:00 on their day, and others in time."""

    def ask(address: str | None, ref: str, commit: str) -> datetime:
        cycle = int(ref.removeprefix("refs/heads/lock/cycle-"))
        return at(late[cycle], hour=10) if cycle in late else at(date(2026, 1, 5))

    return ask


def silent(address: str | None, ref: str, commit: str) -> datetime:
    raise LockTimeError("there was no answer")


def elsewhere(address: str | None, ref: str, commit: str) -> datetime:
    """A log in which somebody created the branch at another commit first."""
    raise UncountedLockError(f"GitHub shows that {ref} was first created at another commit")


def must_not_ask(address: str | None, ref: str, commit: str) -> datetime:
    raise AssertionError("GitHub was asked")


def with_plan(place: Place, cycle: int, **changes: object) -> None:
    """Merge a plan for the cycle, which has no candidate unless changes gives one."""
    plan = json.dumps(PLAN | {"cycle": cycle} | changes)
    place.merge({f"cycles/{cycle:02d}/plan.md": "Ours.\n", f"cycles/{cycle:02d}/cycle.json": plan})
