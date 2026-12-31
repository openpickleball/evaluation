# SPDX-License-Identifier: AGPL-3.0-or-later
"""The two-way interval for many values on the same matches, with its draws made once.

The draws of intervals.two_way_interval depend on the seed, the dates and the players, and not on
the values. A study that compares many candidates on one window would make the same draws for each.
A test holds this to the same ends as two_way_interval.
"""

import math
import random
from collections.abc import Sequence

from ..intervals import RESAMPLES, SEED, SINGLE_DATES, Interval, PlayedMatch, percentile

_TAIL = 0.025


class SharedIntervals:
    def __init__(self, matches: Sequence[PlayedMatch], resamples: int = RESAMPLES) -> None:
        self._order = sorted(
            range(len(matches)), key=lambda at: (matches[at].played_on, matches[at].match_id)
        )
        dates: dict[object, int] = {}
        players: dict[str, int] = {}
        self._clusters: list[tuple[int, tuple[int, ...]]] = []
        for at in self._order:
            match = matches[at]
            day = dates.setdefault(match.played_on, len(dates))
            four = tuple(players.setdefault(p, len(players)) for p in sorted(set(match.players)))
            self._clusters.append((day, four))
        if len(dates) <= SINGLE_DATES or len({len(four) for _, four in self._clusters}) != 1:
            raise ValueError("these matches have no two-way interval")
        self._sizes = (len(dates), len(players))
        rng = random.Random(SEED)
        self._draws = [(_draw(rng, len(dates)), _draw(rng, len(players))) for _ in range(resamples)]

    def interval(self, values: Sequence[float]) -> Interval:
        if len(values) != len(self._order):
            raise ValueError("an interval needs one value for each match")
        estimate = math.fsum(values) / len(values)
        dates, players = ([0.0] * size for size in self._sizes)
        for at, (day, four) in zip(self._order, self._clusters, strict=True):
            change = values[at] - estimate
            dates[day] += change
            for player in four:
                players[player] += change
        means = sorted(
            estimate + (math.sumprod(days, dates) + math.sumprod(people, players)) / len(values)
            for days, people in self._draws
        )
        return Interval(estimate, percentile(means, _TAIL), percentile(means, 1 - _TAIL))


def _draw(rng: random.Random, count: int) -> list[float]:
    """The times each cluster was drawn, minus 1, in the draws of the method's interval."""
    changes = [-1.0] * count
    for _ in range(count):
        changes[rng.randrange(count)] += 1
    return changes
