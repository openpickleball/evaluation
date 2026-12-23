# SPDX-License-Identifier: AGPL-3.0-or-later
"""The metrics of METHOD.md section 5.

Each one is a mean over matches, so each is a function of one match: what was
predicted and what was observed, both from team A's side. The values of single
matches also feed the intervals and the paired differences.

The two rank correlations at the end serve the simulations, where the true order
of the players is known.
"""

import math
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import combinations

PROBABILITY_CLIP = 0.000001
_BINS = 10

type Metric = Callable[[float, float], float]


@dataclass(frozen=True)
class Bin:
    """One bin of a reliability or point-share table: two means and a count of matches."""

    lower: float
    predicted: float
    observed: float
    count: int


def squared_error(predicted: float, observed: float) -> float:
    return (predicted - observed) ** 2


# The Brier score is the squared error of a win probability against 1 or 0.
brier = squared_error


def log_loss(predicted: float, won: float) -> float:
    clipped = min(max(predicted, PROBABILITY_CLIP), 1 - PROBABILITY_CLIP)
    return -math.log(clipped if won else 1 - clipped)


def accuracy(predicted: float, won: float) -> float:
    """1 when the favourite won and 0 when it lost. An even call counts half."""
    if predicted == 0.5:
        return 0.5
    return float((predicted > 0.5) == bool(won))


def absolute_error(predicted: float, observed: float) -> float:
    return abs(observed - predicted)


def favourite_bias(predicted: float, observed: float) -> float:
    """The favourite's actual minus expected point share. Negative means overconfident."""
    return observed - predicted if predicted >= 0.5 else predicted - observed


def mean_of(metric: Metric, predicted: Sequence[float], observed: Sequence[float]) -> float:
    return _mean([metric(p, o) for p, o in zip(predicted, observed, strict=True)])


def bins(predicted: Sequence[float], observed: Sequence[float]) -> tuple[Bin, ...]:
    """The table's ten bins of predicted value, each 0.1 wide, without the empty ones."""
    members: dict[int, list[tuple[float, float]]] = {}
    for p, o in zip(predicted, observed, strict=True):
        members.setdefault(bin_index(p), []).append((p, o))
    if not members:
        raise ValueError("there are no matches to average")
    return tuple(
        Bin(
            lower=index / _BINS,
            predicted=_mean([p for p, _ in pairs]),
            observed=_mean([o for _, o in pairs]),
            count=len(pairs),
        )
        for index, pairs in sorted(members.items())
    )


def spearman(x: Sequence[float], y: Sequence[float]) -> float:
    """The correlation of the ranks, where equal values share their mean rank."""
    return statistics.correlation(x, y, method="ranked")


def kendall_tau(x: Sequence[float], y: Sequence[float]) -> float:
    """Kendall's tau-b, which corrects for equal values in x or in y."""
    agree = differ_x = differ_y = 0
    for (x1, y1), (x2, y2) in combinations(zip(x, y, strict=True), 2):
        order_x = (x1 > x2) - (x1 < x2)
        order_y = (y1 > y2) - (y1 < y2)
        agree += order_x * order_y
        differ_x += order_x != 0
        differ_y += order_y != 0
    if not differ_x or not differ_y:
        raise ValueError("a rank correlation needs values that differ")
    return agree / math.sqrt(differ_x * differ_y)


def _mean(values: Sequence[float]) -> float:
    if not values:
        raise ValueError("there are no matches to average")
    return sum(values) / len(values)


def bin_index(value: float) -> int:
    """The number of a value's bin: the last one that starts at or below the value.

    The edges are compared as the table prints them, because value * 10 can round
    to the wrong side of one.
    """
    if not 0 <= value <= 1:
        raise ValueError("a binned value must be from 0 to 1")
    return max(index for index in range(_BINS) if index / _BINS <= value)
