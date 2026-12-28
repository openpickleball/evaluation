# SPDX-License-Identifier: AGPL-3.0-or-later
"""The bootstrap intervals of METHOD.md section 7, for a mean over matches."""

import math
import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from . import OpenEvalError

RESAMPLES = 2000
SEED = 20261114
_TAIL = 0.025  # 95% intervals
# With so many dates or fewer, the ends of a date interval are the means of single dates. Of d
# dates, one resample in d to the power of d draws the lowest date only: 1 in 4 for two dates and
# 1 in 27 for three, which is more than the tail. Of four dates it is 1 in 256, so an end is a mix.
# A date with one match would give its result away. So no such interval is made, and this module is
# the one place that keeps the rule: a table has nothing to guard.
SINGLE_DATES = 3


class IntervalError(OpenEvalError):
    """These matches cannot be resampled."""


class PlayedMatch(Protocol):
    """What an interval needs to know of a match. The engine's predictions have it."""

    @property
    def match_id(self) -> str: ...
    @property
    def played_on(self) -> date: ...
    @property
    def players(self) -> tuple[str, ...]: ...


@dataclass(frozen=True)
class Interval:
    estimate: float
    low: float
    high: float


def two_way_interval(
    matches: Sequence[PlayedMatch], values: Sequence[float], resamples: int = RESAMPLES
) -> Interval:
    """The decision interval: dates and players resampled independently.

    Only a test gives another number of resamples than the method's.

    A match's weight changes by the times its date was drawn, minus 1, and the same
    for each of its players. These changes add up, so every resampled mean comes
    from the sums of the dates and of the players.

    When every match has the same players, their sums are 0 and only the dates are left. On
    SINGLE_DATES dates or fewer the ends would then give single dates, so there is none.
    """
    pairs = _in_order(matches, values)
    estimate = _mean(values)
    dates: dict[date, float] = {}
    players: dict[str, float] = {}
    sizes = set()
    for match, value in pairs:
        # Sorted, because the draws go to the players in the order they are first seen.
        four = sorted(set(match.players))
        sizes.add(len(four))
        dates[match.played_on] = dates.get(match.played_on, 0.0) + (value - estimate)
        for player in four:
            players[player] = players.get(player, 0.0) + (value - estimate)
    # With unequal numbers the players' sums do not cancel, and the interval is too narrow.
    if len(sizes) != 1:
        raise IntervalError("a two-way interval needs matches with the same number of players")
    if len(players) < 2:
        raise IntervalError("a two-way interval needs at least 2 players")
    if len(dates) <= SINGLE_DATES and sizes == {len(players)}:
        raise IntervalError(
            "a two-way interval of the same players in every match on "
            f"{SINGLE_DATES} dates or fewer would give the values of single dates"
        )
    rng = random.Random(SEED)
    means = [
        estimate + (_change(rng, dates.values()) + _change(rng, players.values())) / len(pairs)
        for _ in range(resamples)
    ]
    return _interval(estimate, means)


def date_interval(
    matches: Sequence[PlayedMatch], values: Sequence[float], resamples: int = RESAMPLES
) -> Interval:
    """Only the dates resampled. Too narrow, because players recur across dates.

    There is none on SINGLE_DATES dates or fewer, because its ends would be those of single dates.
    """
    dates: dict[date, list[float]] = {}
    for match, value in _in_order(matches, values):
        dates.setdefault(match.played_on, []).append(value)
    if len(dates) <= SINGLE_DATES:
        raise IntervalError(
            f"a date interval on {SINGLE_DATES} dates or fewer would give the values of single "
            "dates"
        )
    days = [(math.fsum(day), len(day)) for day in dates.values()]
    rng = random.Random(SEED)
    means = []
    for _ in range(resamples):
        drawn = [days[rng.randrange(len(days))] for _ in days]
        means.append(math.fsum(total for total, _ in drawn) / sum(count for _, count in drawn))
    return _interval(_mean(values), means)


def _in_order(
    matches: Sequence[PlayedMatch], values: Sequence[float]
) -> list[tuple[PlayedMatch, float]]:
    """The matches with their values by date and match id, because the draws follow the order."""
    pairs = sorted(
        zip(matches, values, strict=True), key=lambda pair: (pair[0].played_on, pair[0].match_id)
    )
    if len({match.played_on for match, _ in pairs}) < 2:
        raise IntervalError("an interval needs matches on at least 2 dates")
    return pairs


def _mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values)


def _change(rng: random.Random, sums: Iterable[float]) -> float:
    """The sum of (times drawn - 1) * sum, over the clusters of one resample."""
    clusters = list(sums)
    drawn = [0] * len(clusters)
    for _ in clusters:
        drawn[rng.randrange(len(clusters))] += 1
    return math.fsum((times - 1) * cluster for times, cluster in zip(drawn, clusters, strict=True))


def _interval(estimate: float, means: list[float]) -> Interval:
    means.sort()
    return Interval(estimate, percentile(means, _TAIL), percentile(means, 1 - _TAIL))


def percentile(ordered: Sequence[float], share: float) -> float:
    """A percentile, interpolated between the two values around it."""
    position = share * (len(ordered) - 1)
    below = int(position)
    above = min(below + 1, len(ordered) - 1)
    return ordered[below] + (ordered[above] - ordered[below]) * (position - below)
