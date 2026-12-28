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
# With so many dates or fewer there is no interval, whoever played and however many matches a date
# has. The ends of a date interval are then the means of single dates. Of d dates, one resample in
# d to the power of d draws the lowest date only: 1 in 4 for two dates and 1 in 27 for three, which
# is more than the tail. Of four dates it is 1 in 256, so an end is a mix. The ends of a two-way
# interval give single dates too: the seed and the line-ups are known, so a reader can draw the
# resamples again and solve the few sums that are not. A date can have one match. So on
# these dates no interval is worked out at all.
SINGLE_DATES = 3
# On fewer dates than these an interval can decide, and no public number may come from its ends.
# With the seed, the dates and the line-ups a reader can find out which results of the matches lead
# to these ends, and on few dates that can settle the result of a single match. The number comes
# from measurements and is no proof (METHOD.md, section 7). rows.estimate and rows.by_date keep
# this rule for every table, unless a caller asks for the private interval.
LEAST_SHOWN_DATES = 30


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


def can_be_shown(matches: Iterable[PlayedMatch]) -> bool:
    """Whether these matches are on enough dates for a public file to have their interval."""
    return len({match.played_on for match in matches}) >= LEAST_SHOWN_DATES


def two_way_interval(
    matches: Sequence[PlayedMatch], values: Sequence[float], resamples: int = RESAMPLES
) -> Interval:
    """The decision interval: dates and players resampled independently.

    Only a test gives another number of resamples than the method's.

    A match's weight changes by the times its date was drawn, minus 1, and the same
    for each of its players. These changes add up, so every resampled mean comes
    from the sums of the dates and of the players.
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
    rng = random.Random(SEED)
    means = [
        estimate + (_change(rng, dates.values()) + _change(rng, players.values())) / len(pairs)
        for _ in range(resamples)
    ]
    return _interval(estimate, means)


def date_interval(
    matches: Sequence[PlayedMatch], values: Sequence[float], resamples: int = RESAMPLES
) -> Interval:
    """Only the dates resampled. Too narrow, because players recur across dates."""
    dates: dict[date, list[float]] = {}
    for match, value in _in_order(matches, values):
        dates.setdefault(match.played_on, []).append(value)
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
    """The matches with their values by date and match id, because the draws follow the order.

    Both intervals begin here, so here is the rule that so few dates have none.
    """
    pairs = sorted(
        zip(matches, values, strict=True), key=lambda pair: (pair[0].played_on, pair[0].match_id)
    )
    if len({match.played_on for match, _ in pairs}) <= SINGLE_DATES:
        raise IntervalError(
            f"an interval needs matches on more than {SINGLE_DATES} dates, because on so few its "
            "ends would give the results of single dates"
        )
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
