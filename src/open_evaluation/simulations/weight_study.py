# SPDX-License-Identifier: AGPL-3.0-or-later
"""The study of how often the fit of the team weight is right (issue #14).

The seed, the sizes, the worlds, the true weights, the measures, the bars and the reading rules
were fixed before any result was seen, in docs/plans/2026-12-27-issue-14-team-weight-study.md.

The fit and the rule that offers a value are those of the command fit-team-weight. Nothing here
has a copy of either. Every rate of an offer is over all leagues of its cell, so a league without
a fit is one in which nothing was offered.
"""

import math
import statistics
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from itertools import groupby

from .. import weight_fit
from ..intervals import Interval
from ..team_weight import NO_CHANGE
from ..weight_fit import GridFit, Reason, WeightFit
from .study import paired_interval
from .suite import in_processes
from .weight_leagues import BASE, TRUE_WEIGHTS, WORLDS, WeightWorld, grow, seed_of

NAME = "team-weight"
SEED = 20261229
FALSE_ALARM_BAR = 0.05
# A weight is usually found, or usually missed, when this holds in ENOUGH_WORLDS worlds.
FOUND_BAR = 0.80
MISSED_BAR = 0.50
ENOUGH_WORLDS = 5
BIAS_BAR = 0.02  # a quarter of the way from 0.50 to 0.58
LEAST_VALUES = 20  # leagues that a reading of a mean needs
COVERED = 0.95
_TAIL = 0.025  # 95% intervals
_Z = statistics.NormalDist().inv_cdf(1 - _TAIL)
# Why a league can have no fit. Every other reason comes after there is one.
NO_FIT_REASONS: tuple[Reason, ...] = ("too_few_matches", "flat", "grid_end")


@dataclass(frozen=True)
class Sizes:
    leagues: int = 200  # in each world with each true weight
    matches: tuple[int, ...] = (400, 800, 1600, 3200, 6400)  # that can be scored

    def __post_init__(self) -> None:
        if self.leagues < 2:
            raise ValueError("an interval needs at least two leagues")
        if not self.matches or list(self.matches) != sorted(set(self.matches)):
            raise ValueError("the sizes have to grow")


SIZES = Sizes()


class Decider(StrEnum):
    """The interval that the rule reads. The command reads the two-way one."""

    TWO_WAY = "two-way"
    DATE = "date"


# What is taken from a league


@dataclass(frozen=True)
class Look:
    """One league at one size."""

    world: str
    weight: str  # the name of the true weight
    league: int
    size: int
    found: WeightFit
    offered_by_date: float | None  # what the rule would offer from the date interval
    # The slope of the ratings on true skill, in each half of the players by true skill.
    weaker: float
    stronger: float

    def offered(self, decider: Decider) -> float | None:
        return self.found.offered if decider is Decider.TWO_WAY else self.offered_by_date

    def interval(self, decider: Decider) -> Interval | None:
        return self.found.two_way if decider is Decider.TWO_WAY else self.found.by_date


@dataclass(frozen=True)
class _Task:
    world: WeightWorld
    weight: str
    truth: float
    seed: int
    number: int
    sizes: tuple[int, ...]


def _look(task: _Task) -> list[Look]:
    """One league at each size."""
    rng = seed_of(task.seed, task.world.name, task.weight, task.number)
    live = BASE.start()
    rated = 0
    looks = []
    for size, grown in zip(task.sizes, grow(rng, task.world, task.truth, task.sizes), strict=True):
        # The sizes are nested, so the ratings go on from those of the last one.
        for match in grown.matches[rated:]:
            live.record(match)
        rated = len(grown.matches)
        ratings = {player: live.truth_rating(player) for player in grown.skill}
        weaker, stronger = halves(ratings, grown.skill)
        found = weight_fit.fit_weight(grown.matches, BASE.cfg)
        looks.append(
            Look(
                world=task.world.name,
                weight=task.weight,
                league=task.number,
                size=size,
                found=found,
                offered_by_date=offer_by_date(found),
                weaker=weaker,
                stronger=stronger,
            )
        )
    return looks


def offer_by_date(found: WeightFit) -> float | None:
    """What the rule of the command would offer if the date interval decided."""
    grid = GridFit(found.losses, found.best, found.fit, None)
    offered, _ = weight_fit.verdict(found.matches, grid, found.by_date)
    return offered


def halves(ratings: Mapping[str, float], skill: Mapping[str, float]) -> tuple[float, float]:
    """The slope of the ratings on true skill among the weaker and the stronger players."""
    order = sorted(skill, key=lambda player: (skill[player], player))
    middle = len(order) // 2
    weaker, stronger = (
        statistics.linear_regression([skill[p] for p in half], [ratings[p] for p in half]).slope
        for half in (order[:middle], order[middle:])
    )
    return weaker, stronger


@dataclass(frozen=True)
class WeightResults:
    seed: int
    sizes: Sizes
    worlds: tuple[WeightWorld, ...]
    weights: Mapping[str, float]
    looks: tuple[Look, ...]

    @cached_property
    def cells(self) -> dict[tuple[str, str, int], list[Look]]:
        """The leagues of each world, true weight and size."""
        found: dict[tuple[str, str, int], list[Look]] = {
            (world.name, weight, size): []
            for world in self.worlds
            for weight in self.weights
            for size in self.sizes.matches
        }
        for look in self.looks:
            found[look.world, look.weight, look.size].append(look)
        return found

    @property
    def nothing(self) -> tuple[str, ...]:
        """The true weight with nothing to find, by name."""
        return tuple(name for name, truth in self.weights.items() if truth == NO_CHANGE)

    @property
    def something(self) -> tuple[str, ...]:
        return tuple(name for name in self.weights if name not in self.nothing)


def run_team_weight(
    seed: int,
    sizes: Sizes,
    jobs: int,
    worlds: Sequence[WeightWorld] = WORLDS,
    weights: Mapping[str, float] = TRUE_WEIGHTS,
) -> WeightResults:
    """Every league of every cell. The number of jobs changes no result."""
    tasks = [
        _Task(world, name, truth, seed, number, sizes.matches)
        for world in worlds
        for name, truth in weights.items()
        for number in range(sizes.leagues)
    ]
    looks = tuple(look for found in in_processes(_look, tasks, jobs) for look in found)
    return WeightResults(seed, sizes, tuple(worlds), weights, looks)


# Rates of an offer


@dataclass(frozen=True)
class Rate:
    count: int
    of: int

    @property
    def share(self) -> float | None:
        return self.count / self.of if self.of else None

    @property
    def interval(self) -> Interval | None:
        """The 95% Wilson interval."""
        if not self.of:
            return None
        share, extra = self.count / self.of, _Z**2 / self.of
        middle = (share + extra / 2) / (1 + extra)
        half = math.sqrt(extra * (share * (1 - share) + extra / 4)) / (1 + extra)
        # At a rate of 0 or 1 that end is exact, and rounding must not move it.
        low = 0.0 if self.count == 0 else middle - half
        high = 1.0 if self.count == self.of else middle + half
        return Interval(share, low, high)


@dataclass(frozen=True)
class OfferRow:
    """How often a value was offered. Without a size it is at one size at least."""

    world: str
    weight: str
    size: int | None
    decider: Decider
    rate: Rate


def offer_rows(results: WeightResults) -> list[OfferRow]:
    """Questions a and c: each world, true weight and size."""
    return [
        OfferRow(*cell, decider, _rate(look.offered(decider) is not None for look in looks))
        for cell, looks in results.cells.items()
        for decider in Decider
    ]


def repeated_rows(results: WeightResults) -> list[OfferRow]:
    """Question b: a league counts when at least one of its sizes has an offer."""
    rows = []
    for world in results.worlds:
        for weight in results.nothing:
            own = sorted(
                (one for one in results.looks if (one.world, one.weight) == (world.name, weight)),
                key=lambda look: look.league,
            )
            leagues = [list(looks) for _, looks in groupby(own, key=lambda look: look.league)]
            for decider in Decider:
                offers = (any(o.offered(decider) is not None for o in looks) for looks in leagues)
                rows.append(OfferRow(world.name, weight, None, decider, _rate(offers)))
    return rows


def _rate(hits: Iterable[bool]) -> Rate:
    found = list(hits)
    return Rate(sum(found), len(found))


def false_alarm_rows(results: WeightResults) -> list[OfferRow]:
    """The cells that the bar reads."""
    return [
        row
        for row in offer_rows(results)
        if row.weight in results.nothing and row.decider is Decider.TWO_WAY
    ]


def failing_cells(results: WeightResults) -> list[OfferRow]:
    """The cells whose interval lies wholly above the bar. The bar holds when there is none."""
    return [row for row in false_alarm_rows(results) if row.rate.interval.low > FALSE_ALARM_BAR]


class Finding(StrEnum):
    FOUND = "usually found"
    MISSED = "usually missed"
    NEITHER = "neither"


@dataclass(frozen=True)
class FindingRow:
    """How often the rule finds a true weight at one size, over the worlds."""

    weight: str
    size: int
    above: int  # worlds whose interval lies wholly above FOUND_BAR
    below: int  # worlds whose interval lies wholly below MISSED_BAR
    finding: Finding


def finding_rows(results: WeightResults) -> list[FindingRow]:
    offers = {
        (row.world, row.weight, row.size): row.rate.interval
        for row in offer_rows(results)
        if row.decider is Decider.TWO_WAY
    }
    rows = []
    for weight in results.something:
        for size in results.sizes.matches:
            own = [offers[world.name, weight, size] for world in results.worlds]
            above = sum(interval.low > FOUND_BAR for interval in own)
            below = sum(interval.high < MISSED_BAR for interval in own)
            finding = Finding.NEITHER
            if above >= ENOUGH_WORLDS:
                finding = Finding.FOUND
            elif below >= ENOUGH_WORLDS:
                finding = Finding.MISSED
            rows.append(FindingRow(weight, size, above, below, finding))
    return rows


# How far the fits are off


class Kind(StrEnum):
    FITS = "all fits"
    OFFERED = "offered values"


class Lean(StrEnum):
    HIGH = "too high"
    LOW = "too low"
    SMALL = "small"
    NOT_SETTLED = "not settled"


@dataclass(frozen=True)
class BiasRow:
    world: str
    weight: str
    size: int
    kind: Kind
    leagues: int  # that have such a value
    mean: float | None  # of the value minus the true weight
    interval: Interval | None
    sd: float | None
    lean: Lean


def bias_rows(results: WeightResults) -> list[BiasRow]:
    rows = []
    for (world, weight, size), looks in results.cells.items():
        for kind in Kind:
            values = [one.found.fit if kind is Kind.FITS else one.found.offered for one in looks]
            off = [value - results.weights[weight] for value in values if value is not None]
            interval = paired_interval(off, _TAIL) if len(off) > 1 else None
            rows.append(
                BiasRow(
                    world=world,
                    weight=weight,
                    size=size,
                    kind=kind,
                    leagues=len(off),
                    mean=statistics.fmean(off) if off else None,
                    interval=interval,
                    sd=statistics.stdev(off) if len(off) > 1 else None,
                    lean=read_lean(interval, len(off)),
                )
            )
    return rows


def read_lean(interval: Interval | None, leagues: int) -> Lean:
    # A few equal offers have an interval without width, which says nothing.
    if interval is None or leagues < LEAST_VALUES:
        return Lean.NOT_SETTLED
    if interval.low > BIAS_BAR:
        return Lean.HIGH
    if interval.high < -BIAS_BAR:
        return Lean.LOW
    if -BIAS_BAR <= interval.low and interval.high <= BIAS_BAR:
        return Lean.SMALL
    return Lean.NOT_SETTLED


def lasting_bias(results: WeightResults) -> list[BiasRow]:
    """The means of the fits that are still too high or too low at the largest size."""
    return [row for row in last_bias(results) if row.lean in (Lean.HIGH, Lean.LOW)]


def last_bias(results: WeightResults) -> list[BiasRow]:
    """The mean of all fits of each world and true weight at the largest size."""
    largest = results.sizes.matches[-1]
    return [r for r in bias_rows(results) if r.size == largest and r.kind is Kind.FITS]


# How often an interval has the true weight in it


class Coverage(StrEnum):
    LESS = "covers less than 95%"
    MORE = "covers more than 95%"
    UNCLEAR = "not told apart from 95%"


@dataclass(frozen=True)
class CoverageRow:
    world: str
    weight: str
    size: int
    decider: Decider
    rate: Rate  # among the leagues that have an interval
    coverage: Coverage


def coverage_rows(results: WeightResults) -> list[CoverageRow]:
    rows = []
    for cell, looks in results.cells.items():
        truth = results.weights[cell[1]]
        for decider in Decider:
            intervals = [found for one in looks if (found := one.interval(decider)) is not None]
            rate = _rate(interval.low <= truth <= interval.high for interval in intervals)
            rows.append(CoverageRow(*cell, decider, rate, read_coverage(rate)))
    return rows


def read_coverage(rate: Rate) -> Coverage:
    interval = rate.interval
    if interval is None:
        return Coverage.UNCLEAR
    if interval.high < COVERED:
        return Coverage.LESS
    return Coverage.MORE if interval.low > COVERED else Coverage.UNCLEAR


# The leagues without a fit, and how compressed the ratings are


@dataclass(frozen=True)
class NoFitRow:
    world: str
    weight: str
    size: int
    leagues: int
    without: int
    reasons: tuple[tuple[Reason, int], ...]


def no_fit_rows(results: WeightResults) -> list[NoFitRow]:
    rows = []
    for cell, looks in results.cells.items():
        reasons = Counter(look.found.reason for look in looks if look.found.fit is None)
        rows.append(
            NoFitRow(
                *cell,
                leagues=len(looks),
                without=reasons.total(),
                reasons=tuple((reason, reasons[reason]) for reason in NO_FIT_REASONS),
            )
        )
    return rows


@dataclass(frozen=True)
class StretchRow:
    world: str
    weight: str
    size: int
    half: str
    leagues: int
    interval: Interval  # of the mean slope


HALVES = ("weaker", "stronger")


def stretch_rows(results: WeightResults) -> list[StretchRow]:
    return [
        StretchRow(
            *cell, half, len(looks), paired_interval([getattr(o, half) for o in looks], _TAIL)
        )
        for cell, looks in results.cells.items()
        for half in HALVES
    ]
