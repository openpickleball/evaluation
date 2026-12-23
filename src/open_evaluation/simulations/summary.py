# SPDX-License-Identifier: AGPL-3.0-or-later
"""Summaries of one quantity over the replicates of a scenario."""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from ..intervals import percentile


@dataclass(frozen=True)
class Band:
    """The median and the 10th and 90th percentiles over the replicates."""

    median: float
    p10: float
    p90: float


@dataclass(frozen=True)
class WithinSummary:
    """How many matches it took to stay within a tolerance of a target."""

    tolerance: float
    matches: Band | None  # over the replicates that did
    never: int  # how many did not


def band(values: Sequence[float]) -> Band:
    if not values:
        raise ValueError("there are no replicates to summarize")
    ordered = sorted(values)
    return Band(statistics.median(ordered), percentile(ordered, 0.1), percentile(ordered, 0.9))


def some_band(values: Sequence[float]) -> Band | None:
    """The band, or None when no replicate has a value."""
    return band(values) if values else None


def stays_within(values: Sequence[float], target: float, tolerance: float) -> int | None:
    """The first index from which every value is within the tolerance, or None."""
    first = len(values)
    while first > 0 and abs(values[first - 1] - target) <= tolerance:
        first -= 1
    return first if first < len(values) else None


def summarize_within(
    runs: Sequence[tuple[Sequence[float], float]], tolerance: float
) -> WithinSummary:
    """Each run holds the values after match 1, 2 and so on, and its target."""
    found = [stays_within(values, target, tolerance) for values, target in runs]
    settled = [index + 1.0 for index in found if index is not None]
    return WithinSummary(tolerance, some_band(settled), never=len(found) - len(settled))


def bands(runs: Sequence[object], *names: str) -> dict[str, Band]:
    """The band of each named field over the runs."""
    return {name: band([getattr(run, name) for run in runs]) for name in names}
