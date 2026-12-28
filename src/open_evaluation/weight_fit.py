# SPDX-License-Identifier: AGPL-3.0-or-later
"""The fit of the team weight on older matches, and whether it gives a value for a cycle plan.

The weight with the lowest loss is found on a grid, and then on the parabola through the best grid
value and its two neighbors. The loss is the mean squared error of the expected point share. This
is not the metric that judges a cycle (METHOD.md section 9 has the fit before the lock).
"""

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from itertools import product
from typing import Literal

from open_engine import Config, Match, PrequentialPrediction

from . import OpenEvalError
from .eligibility import eligible
from .intervals import Interval, IntervalError, date_interval, two_way_interval
from .simulations.suite import in_processes
from .team_weight import NO_CHANGE, predict_weighted

_STEPS = 10
GRID = tuple(n / _STEPS for n in range(_STEPS + 1))
# What k_min and k_max are multiplied with, for information only.
K_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
MIN_MATCHES = 400
_SAME_LOSS = 1e-12
# What every text on a fitted weight has to say.
WARNINGS = (
    "A weight above 0.5 can also come from something that looks like it: compressed ratings, "
    "skewed skills or fixed partners.",
    "In a simulated world with compressed ratings, whose strength we chose, and equal weights, "
    "this rule gave a value by mistake in 16.5% of the leagues for one fit and 17.0% for five "
    "looks, the last at 6,400 matches. One fit at a smaller size did so in at most 1.0%. In six "
    "other worlds the rule never did, in 200 leagues each. It also misses much: in most of the "
    "worlds, more than half of the leagues with a true weight of 0.58 were missed at every size, "
    "and of those with 2/3 up to 3,200 matches (reports/team-weight-2026-12/team-weight.md).",
)

Reason = Literal["too_few_matches", "flat", "grid_end", "one_date", "not_above", "rounded"]


@dataclass(frozen=True)
class GridFit:
    """The mean loss at each weight of the grid, the best of them and the fit.

    best is None when the losses point to no weight, and fit also when best is an end of the grid.
    values has a value for each match, whose mean is the fit. The mean over a resample is, to
    first order, the fit that the resample would have.
    """

    losses: tuple[float, ...]
    best: float | None
    fit: float | None
    values: tuple[float, ...] | None


@dataclass(frozen=True)
class OtherK:
    """The fit with the k_min and k_max, among some near those of the release, of lowest loss."""

    k_min_factor: float
    k_max_factor: float
    loss: float
    best: float | None
    fit: float | None


@dataclass(frozen=True)
class WeightFit:
    """The fit on one ledger. Nothing in it is rounded but offered, the value for a plan.

    The two-way interval decides. The one over dates alone is too narrow, because players recur
    across dates, and there is none on 3 dates or fewer. reason says why no value is offered.
    """

    matches: int
    dates: int
    losses: tuple[float, ...]
    best: float | None
    fit: float | None
    two_way: Interval | None
    by_date: Interval | None
    other_k: OtherK | None
    offered: float | None
    reason: Reason | None


def fit_team_weight(ledger: Iterable[Match], cfg: Config, jobs: int) -> WeightFit:
    """Fit the weight on every match of the ledger. The number of jobs changes no result.

    The caller leaves out the matches after the date of the export.
    """
    matches = list(ledger)
    factors = list(product(K_FACTORS, repeat=2))
    tasks = [(matches, _with_k(cfg, *pair)) for pair in factors]
    runs = dict(zip(factors, in_processes(_replay, tasks, jobs), strict=True))
    scored, losses = runs[1.0, 1.0]
    found = _fit(scored, losses)
    if not scored:
        return found
    # Losses over other matches cannot be compared.
    alike = {pair: rows for pair, (at, rows) in runs.items() if _ids(at) == _ids(scored)}
    return replace(found, other_k=_best_k({pair: fit_grid(rows) for pair, rows in alike.items()}))


def fit_weight(ledger: Iterable[Match], cfg: Config) -> WeightFit:
    """The same fit without the other K values, in this process."""
    return _fit(*_replay((list(ledger), cfg)))


def _fit(scored: Sequence[PrequentialPrediction], losses: Sequence[Sequence[float]]) -> WeightFit:
    if not scored:
        return WeightFit(0, 0, (), None, None, None, None, None, None, "too_few_matches")
    grid = fit_grid(losses)
    dates = len({match.played_on for match in scored})
    two_way = by_date = None
    if grid.values is not None:
        two_way = _or_none(two_way_interval, scored, grid.values)
        by_date = _or_none(date_interval, scored, grid.values)
    offered, reason = verdict(len(scored), grid, two_way)
    return WeightFit(
        matches=len(scored),
        dates=dates,
        losses=grid.losses,
        best=grid.best,
        fit=grid.fit,
        two_way=two_way,
        by_date=by_date,
        other_k=None,
        offered=offered,
        reason=reason,
    )


def _or_none(
    interval: Callable[[Sequence[PrequentialPrediction], Sequence[float]], Interval],
    scored: Sequence[PrequentialPrediction],
    values: Sequence[float],
) -> Interval | None:
    """The interval, or None when the matches are on too few dates for one (METHOD.md, 7)."""
    try:
        return interval(scored, values)
    except IntervalError:
        return None


def _with_k(cfg: Config, k_min_factor: float, k_max_factor: float) -> Config:
    if k_min_factor == k_max_factor == 1:
        return cfg
    k_min, k_max = cfg.k_min * k_min_factor, cfg.k_max * k_max_factor
    return replace(cfg, params_version=None, k_min=k_min, k_max=k_max)


def _replay(
    task: tuple[Sequence[Match], Config],
) -> tuple[list[PrequentialPrediction], list[list[float]]]:
    """The matches that are scored, and the loss of each of them at each weight."""
    ledger, cfg = task
    wanted = {match.match_id for match in eligible(ledger, cfg)}
    runs = [
        [one for one in predict_weighted(ledger, cfg, {"w": w}) if one.match_id in wanted]
        for w in GRID
    ]
    if any(_ids(run) != _ids(runs[0]) for run in runs):
        # The engine's limit on the gap of partners reads the ratings, which follow the weight.
        raise OpenEvalError(
            "with these parameters the engine scores other matches at another weight, so the "
            "losses cannot be compared, and nothing was fitted"
        )
    return runs[0], [[(one.expected - one.actual) ** 2 for one in run] for run in runs]


def _ids(run: Sequence[PrequentialPrediction]) -> list[str]:
    return [one.match_id for one in run]


def _best_k(fits: dict[tuple[float, float], GridFit]) -> OtherK:
    """The fit of lowest loss. Of equal ones, the one nearest to the release's own K."""
    (k_min, k_max), found = min(
        fits.items(),
        key=lambda item: (min(item[1].losses), sum(abs(factor - 1) for factor in item[0])),
    )
    return OtherK(k_min, k_max, min(found.losses), found.best, found.fit)


def fit_grid(losses: Sequence[Sequence[float]]) -> GridFit:
    """The fit from the loss of each match at each weight of the grid."""
    means = tuple(math.fsum(row) / len(row) for row in losses)
    if all(max(one) - min(one) <= _SAME_LOSS for one in zip(*losses, strict=True)):
        return GridFit(means, None, None, None)
    middle = min(range(len(GRID)), key=lambda n: (means[n], abs(GRID[n] - NO_CHANGE)))
    best = GRID[middle]
    if middle in (0, _STEPS):
        return GridFit(means, best, None, None)
    slope, bend = _slope_and_bend(means[middle - 1 : middle + 2])
    if bend <= 0:  # three equal means, although single losses differ
        return GridFit(means, None, None, None)
    away = -slope / bend
    values = []
    for three in zip(*losses[middle - 1 : middle + 2], strict=True):
        its_slope, its_bend = _slope_and_bend(three)
        # The slopes at the fit have the mean 0, so none has to be subtracted.
        values.append(best + away - (its_slope + its_bend * away) / bend)
    return GridFit(means, best, best + away, tuple(values))


def _slope_and_bend(three: Sequence[float]) -> tuple[float, float]:
    """The first and second derivative, in the middle, of the parabola through three losses."""
    low, middle, high = three
    return (high - low) * _STEPS / 2, (high - 2 * middle + low) * _STEPS**2


def verdict(
    matches: int, grid: GridFit, two_way: Interval | None
) -> tuple[float | None, Reason | None]:
    """The value that a plan can use, or the first reason why there is none."""
    if matches < MIN_MATCHES:
        return None, "too_few_matches"
    if grid.best is None:
        return None, "flat"
    if grid.fit is None:
        return None, "grid_end"
    if two_way is None:
        return None, "one_date"
    # The unrounded end decides.
    if two_way.low <= NO_CHANGE:
        return None, "not_above"
    offered = round(grid.fit, 2)
    return (offered, None) if NO_CHANGE < offered < 1 else (None, "rounded")


def explain(found: WeightFit) -> str:
    """Why the fit offers no value, with the numbers that decided. The text is private."""
    match found.reason:
        case "too_few_matches":
            return f"There are {found.matches} matches to fit on, and {MIN_MATCHES} are needed."
        case "flat":
            return (
                "The losses point to no weight. Either the weight changes no loss, for example "
                "because partners never change, or the best weight and its neighbors have the same "
                "mean loss."
            )
        case "grid_end":
            return f"The lowest loss is at {found.best:.2f}, an end of the grid."
        case "one_date":
            return (
                "All matches are of one date, or of too few dates with the same players, so there "
                "is no two-way interval."
            )
        case "not_above":
            low, high = shown(found.two_way.low), shown(found.two_way.high)
            return f"The two-way interval runs from {low} to {high}, so it is not wholly above 0.5."
        case "rounded":
            return f"The fit is {shown(found.fit)}, and rounded to 0.01 no plan can use it."
        case None:
            raise ValueError("this fit offers a value")


def shown(value: float) -> str:
    """The number with two decimals, or with more when it would else look like 0.5.

    A number that rounds to zero has no sign.
    """
    for digits in range(2, 17):
        text = f"{value:.{digits}f}"
        if float(text) != NO_CHANGE or value == NO_CHANGE:
            return text if float(text) else text.removeprefix("-")
    return repr(value)
