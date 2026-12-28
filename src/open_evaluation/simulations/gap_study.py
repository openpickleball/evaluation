# SPDX-License-Identifier: AGPL-3.0-or-later
"""The study of whether the share at a rating gap of one point is measured right (issue #47).

The seed, the sizes, the cells, the bars and the reading rules were fixed before any result was
seen, in docs/plans/2026-12-27-issue-47-rating-gap-evidence.md.

The calculation and the rule are those of rating_gap.py. Nothing here has a copy of either.
"""

import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from math import comb

from ..intervals import Interval
from ..rating_gap import (
    GapReading,
    Outcome,
    Usable,
    estimates_per_rating,
    is_narrow,
    log_odds_per_point,
    read_gap,
    share_at,
    usable_matches,
)
from .gap_leagues import BASE, CELLS, Courts, GapCell, grow, seed_of
from .suite import in_processes
from .weight_study import Rate, Sizes

NAME = "rating-gap"
SEED = 20261230
SIZES = Sizes(leagues=200, matches=(2500, 7500))  # leagues in each cell, and usable matches
ERROR_BAR = 0.02  # points of share, for the median error
RATE_BAR = 0.05  # for verdicts with courts by own estimates, and for sound leagues blocked
_CHANCE = 0.05  # that a 95% interval misses


# What is taken from a league


@dataclass(frozen=True)
class Look:
    """One league at one size."""

    cell: str
    league: int
    size: int
    reading: GapReading
    direct: float | None  # the share when estimates are compared with scores
    by_match: float | None  # the main calculation when every match counts the same


@dataclass(frozen=True)
class _Task:
    cell: GapCell
    seed: int
    number: int
    sizes: tuple[int, ...]


def _look(task: _Task) -> list[Look]:
    """One league at each size."""
    league = grow(seed_of(task.seed, task.cell.name, task.number), task.cell, task.sizes)
    looks = []
    for size, matches in zip(task.sizes, league.sizes, strict=True):
        usable = usable_matches(matches, BASE.cfg, league.estimates, league.before)
        looks.append(
            Look(
                cell=task.cell.name,
                league=task.number,
                size=size,
                reading=read_gap(matches, BASE.cfg, league.estimates, league.before),
                direct=_direct(usable),
                by_match=_by_match(usable),
            )
        )
    return looks


def _direct(usable: Sequence[Usable]) -> float | None:
    found = log_odds_per_point(
        [row.estimate_gap for row in usable],
        [row.won for row in usable],
        [row.points for row in usable],
    )
    return None if found is None else share_at(found)


def _by_match(usable: Sequence[Usable]) -> float | None:
    slope = estimates_per_rating(usable)
    found = log_odds_per_point(
        [row.rating_gap for row in usable],
        [row.won / row.points for row in usable],
        [1] * len(usable),
    )
    if slope is None or found is None or found <= 0:
        return None
    return share_at(found / slope)


@dataclass(frozen=True)
class GapResults:
    seed: int
    sizes: Sizes
    cells: tuple[GapCell, ...]
    looks: tuple[Look, ...]

    @cached_property
    def by_cell(self) -> dict[tuple[GapCell, int], list[Look]]:
        """The leagues of each cell and size."""
        named = {cell.name: cell for cell in self.cells}
        found: dict[tuple[GapCell, int], list[Look]] = {
            (cell, size): [] for cell in self.cells for size in self.sizes.matches
        }
        for look in self.looks:
            found[named[look.cell], look.size].append(look)
        return found


def run_rating_gap(
    seed: int, sizes: Sizes, jobs: int, cells: Sequence[GapCell] = CELLS
) -> GapResults:
    """Every league of every cell. The number of jobs changes no result."""
    tasks = [
        _Task(cell, seed, number, sizes.matches)
        for cell in cells
        for number in range(sizes.leagues)
    ]
    looks = tuple(look for found in in_processes(_look, tasks, jobs) for look in found)
    return GapResults(seed, sizes, tuple(cells), looks)


# Which cell is for what


def is_sound(cell: GapCell) -> bool:
    """Mixed courts and three groups by level or rating, without another habit: cells 1 to 9."""
    return not cell.habit and cell.courts in (Courts.MIXED, Courts.LEVEL, Courts.RATING)


def by_own_estimates(cell: GapCell) -> bool:
    """The cells in which the check has to block: 13 and 14."""
    return cell.courts in (Courts.OWN, Courts.HALF_OWN)


def always_by_own_estimates(cell: GapCell) -> bool:
    """The cell in which the check has to be tried: 13."""
    return cell.courts is Courts.OWN


def is_strict(cell: GapCell) -> bool:
    return cell.courts is Courts.STRICT


def may_not_miss(cell: GapCell) -> bool:
    """The cells that count at the smallest size: 1 to 12."""
    return is_sound(cell) or is_strict(cell)


def has_no_bar(cell: GapCell) -> bool:
    """The cells that set no bar at the largest size: 10 to 12 and 15 to 20."""
    return not is_sound(cell) and not by_own_estimates(cell)


# The readings of a cell


class Recovery(StrEnum):
    RECOVERS = "recovers"
    FAILS = "does not recover"
    NOT_SETTLED = "not settled"
    NOT_PRECISE = "not precise"


@dataclass(frozen=True)
class CellRow:
    """A cell at one size. Every error is a median, and minus the true share."""

    cell: GapCell
    size: int
    leagues: int
    results: int  # leagues with a main result
    narrow: Rate  # leagues whose interval can give a verdict
    error: float | None
    interval: Interval | None  # of that median
    recovery: Recovery
    coverage: Rate  # among the leagues with a main result
    width: float | None  # median
    direct: float | None
    by_match: float | None
    check: float | None
    outcomes: Mapping[Outcome, Rate]


def cell_rows(results: GapResults) -> list[CellRow]:
    return [_row(cell, size, looks) for (cell, size), looks in results.by_cell.items()]


def _row(cell: GapCell, size: int, looks: Sequence[Look]) -> CellRow:
    truth = cell.true_share
    found = [one.reading.main for one in looks if one.reading.main is not None]
    errors = [main.estimate - truth for main in found]
    interval = median_interval(errors)
    narrow = rate_of([is_narrow(main) for main in found], len(looks))
    return CellRow(
        cell=cell,
        size=size,
        leagues=len(looks),
        results=len(found),
        narrow=narrow,
        error=_median(errors),
        interval=interval,
        recovery=read_recovery(narrow, interval),
        coverage=rate_of(main.low <= truth <= main.high for main in found),
        width=_median(main.high - main.low for main in found),
        direct=_error([one.direct for one in looks], truth),
        by_match=_error([one.by_match for one in looks], truth),
        check=_error([one.reading.check for one in looks], truth),
        outcomes={
            outcome: rate_of(one.reading.outcome is outcome for one in looks) for outcome in Outcome
        },
    )


def rate_of(hits: Iterable[bool], of: int | None = None) -> Rate:
    """How many hold. Without a number they are counted among themselves."""
    found = list(hits)
    return Rate(sum(found), len(found) if of is None else of)


def _median(values: Iterable[float]) -> float | None:
    found = list(values)
    return statistics.median(found) if found else None


def _error(shares: Iterable[float | None], truth: float) -> float | None:
    return _median(share - truth for share in shares if share is not None)


def median_interval(values: Iterable[float]) -> Interval | None:
    """The 95% interval of the median by order statistics, or None for fewer than 6 values."""
    ordered = sorted(values)
    count, rank, missed = len(ordered), 0, 0
    # The true median lies below the value of a rank with the chance of fewer heads than it.
    while 2 * (missed + comb(count, rank)) <= _CHANCE * 2**count:
        missed += comb(count, rank)
        rank += 1
    if rank == 0:
        return None
    return Interval(statistics.median(ordered), ordered[rank - 1], ordered[count - rank])


def read_recovery(narrow: Rate, interval: Interval | None) -> Recovery:
    if 2 * narrow.count < narrow.of:
        return Recovery.NOT_PRECISE
    if interval is None:
        return Recovery.NOT_SETTLED
    if -ERROR_BAR <= interval.low and interval.high <= ERROR_BAR:
        return Recovery.RECOVERS
    if interval.low > ERROR_BAR or interval.high < -ERROR_BAR:
        return Recovery.FAILS
    return Recovery.NOT_SETTLED


# Does the method recover the true share


def falling_short(results: GapResults) -> list[CellRow]:
    """The cells that keep the condition of the issue from holding.

    At the largest size every sound cell has to recover. At the smallest, no sound and no strict
    cell may fail to, and one that is not settled does not count against the condition.
    """
    smallest, largest = results.sizes.matches[0], results.sizes.matches[-1]
    return [
        row
        for row in cell_rows(results)
        if (row.size == largest and is_sound(row.cell) and row.recovery is not Recovery.RECOVERS)
        or (row.size == smallest and may_not_miss(row.cell) and row.recovery is Recovery.FAILS)
    ]


def method_recovers(results: GapResults) -> bool:
    return not falling_short(results)


def unbarred_failures(results: GapResults) -> list[CellRow]:
    """The cells without a bar that fail to recover at the largest size."""
    return [
        row
        for row in cell_rows(results)
        if row.size == results.sizes.matches[-1]
        and has_no_bar(row.cell)
        and row.recovery is Recovery.FAILS
    ]


# Does the check work


@dataclass(frozen=True)
class CheckRow:
    """A rate that has to be low. It fails when its whole interval lies above the bar."""

    cell: GapCell | None  # None for all sound cells together
    size: int
    ready: int  # leagues that the rule stops for no other reason than the check
    rate: Rate

    @property
    def fails(self) -> bool:
        interval = self.rate.interval
        return interval is not None and interval.low > RATE_BAR


def verdict_rows(results: GapResults) -> list[CheckRow]:
    """How often courts by own estimates end in a verdict on either side of the range."""
    return [
        CheckRow(
            cell,
            size,
            len(_ready(looks)),
            rate_of(one.reading.outcome in (Outcome.ABOVE, Outcome.BELOW) for one in looks),
        )
        for (cell, size), looks in results.by_cell.items()
        if by_own_estimates(cell)
    ]


def blocked_rows(results: GapResults) -> list[CheckRow]:
    """How often the check blocks a sound league, over all sound cells, at each size."""
    rows = []
    for size in results.sizes.matches:
        looks = [
            look
            for (cell, at), own in results.by_cell.items()
            if at == size and is_sound(cell)
            for look in own
        ]
        rows.append(_blocked(None, size, looks))
    return rows


def blocked_by_cell(results: GapResults) -> list[CheckRow]:
    """The same for each sound cell alone, for information."""
    return [
        _blocked(cell, size, looks)
        for (cell, size), looks in results.by_cell.items()
        if is_sound(cell)
    ]


def _blocked(cell: GapCell | None, size: int, looks: Iterable[Look]) -> CheckRow:
    ready = _ready(looks)
    blocked = rate_of(one.reading.outcome is Outcome.DISAGREE for one in ready)
    return CheckRow(cell, size, len(ready), blocked)


def _ready(looks: Iterable[Look]) -> list[Look]:
    """The leagues that would have a verdict if there were no check."""
    return [one for one in looks if one.reading.outcome is not Outcome.NOT_ENOUGH]


def tried_row(results: GapResults) -> CheckRow:
    """The leagues with courts by own estimates in all rounds, at the largest size."""
    (row,) = (
        row
        for row in verdict_rows(results)
        if row.size == results.sizes.matches[-1] and always_by_own_estimates(row.cell)
    )
    return row


def was_tried(results: GapResults) -> bool:
    """Whether at least half of these leagues are stopped by nothing but the check."""
    row = tried_row(results)
    return 2 * row.ready >= row.rate.of


def check_works(results: GapResults) -> bool:
    """Whether both rates are low enough, and leagues of both kinds were ready to show it."""
    blocked = blocked_rows(results)
    return (
        was_tried(results)
        and blocked[-1].ready > 0
        and not any(row.fails for row in (*verdict_rows(results), *blocked))
    )
