# SPDX-License-Identifier: AGPL-3.0-or-later
"""When a cycle's window ends, from METHOD.md section 8."""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from open_engine import Config, Match

from .eligibility import SIDE_OUT_DOUBLES, Group, eligible

TARGET = 400
_WEEK = timedelta(days=7)


@dataclass(frozen=True)
class Stop:
    """A cycle's stopping date, and the run that set it.

    reached is False when the window ended after 12 months below the target.
    """

    played_on: date
    reached: bool
    set_on: date
    data_version: str


def twelve_month_date(start: date) -> date:
    """The same day 12 months later, or the last day of that month when it has no such day."""
    try:
        return start.replace(year=start.year + 1)
    except ValueError:
        # Only 29 February is missing from another year.
        return date(start.year + 1, 2, 28)


def eligible_dates(
    matches: Iterable[Match], cfg: Config, start: date, group: Group = SIDE_OUT_DOUBLES
) -> list[date]:
    """The dates of the burn-in-eligible matches of a group from start on, in order of play.

    Only those of side-out doubles can end a window.
    """
    found = eligible(matches, cfg, group=group)
    return [match.played_on for match in found if match.played_on >= start]


def find_stop(
    dates: Sequence[date], start: date, today: date, data_version: str, target: int = TARGET
) -> Stop | None:
    """The stop that today's run sets for a window that has none yet, or None.

    dates are the eligible ones since start, in order, and none is after today.
    A cycle's first stop stands, so this is never asked again for that cycle.
    """
    end = twelve_month_date(start)
    if len(dates) >= target and dates[target - 1] <= end:
        return Stop(dates[target - 1], True, today, data_version)
    if today >= end:
        return Stop(end, False, today, data_version)
    return None


def missed_mondays(after: date, today: date, runs: Collection[date]) -> list[date]:
    """The Mondays between the lock date and today, both left out, that had no run."""
    # weekday() is 0 on a Monday.
    monday = after + timedelta(days=7 - after.weekday())
    missed = []
    while monday < today:
        if monday not in runs:
            missed.append(monday)
        monday += _WEEK
    return missed
