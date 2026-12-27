# SPDX-License-Identifier: AGPL-3.0-or-later
"""Results of the study of the team weight: of a tiny run, and made up for every cell."""

import random
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cache

from open_evaluation.intervals import Interval
from open_evaluation.simulations.weight_leagues import TRUE_WEIGHTS, WORLDS, WeightWorld
from open_evaluation.simulations.weight_study import (
    Look,
    Sizes,
    WeightResults,
    run_team_weight,
)
from open_evaluation.weight_fit import WeightFit

SMALL_SEED = 7
SMALL_SIZES = Sizes(leagues=2, matches=(12, 30))
FEW_WORLDS = (
    WeightWorld("changing skill", players=24, courts=2, step_sd=0.03),
    WeightWorld("mostly fixed partners", players=24, courts=2, pairs=8),
)
FEW_WEIGHTS = {"0.50": 0.5, "2/3": 2 / 3}


@cache
def small_team_weight() -> WeightResults:
    """A run in this process."""
    return run_team_weight(SMALL_SEED, SMALL_SIZES, 1, FEW_WORLDS, FEW_WEIGHTS)


@dataclass(frozen=True)
class Case:
    """Which league at which size a made-up row is for."""

    world: str
    weight: str
    size: int
    league: int

    @property
    def truth(self) -> float:
        return TRUE_WEIGHTS[self.weight]


def no_fit(case: Case, reason: str = "grid_end") -> WeightFit:
    best = None if reason == "flat" else 1.0
    return WeightFit(case.size, 9, (), best, None, None, None, None, None, reason)


def with_fit(
    case: Case,
    fit: float,
    two_way: tuple[float, float],
    by_date: tuple[float, float] | None = None,
    offered: bool | None = None,
) -> WeightFit:
    """A fit with these intervals. What is offered follows from the two-way one, or is given."""
    wide = Interval(fit, *two_way)
    if offered is None:
        offered = wide.low > 0.5
    return WeightFit(
        matches=case.size,
        dates=case.size // 40,
        losses=(),
        best=round(fit, 1),
        fit=fit,
        two_way=wide,
        by_date=wide if by_date is None else Interval(fit, *by_date),
        other_k=None,
        offered=round(fit, 2) if offered else None,
        reason=None if offered else "not_above",
    )


def mixed(case: Case) -> WeightFit:
    """Something of every kind, and another number in every cell."""
    rng = random.Random(f"{SMALL_SEED} {case}")
    # So that each cell has another mean and other rates.
    cell = random.Random(f"{case.world} {case.weight} {case.size}")
    if rng.random() < 0.04 + 0.1 * cell.random():
        return no_fit(case, rng.choice(("grid_end", "grid_end", "flat")))
    fit = case.truth + cell.uniform(-0.08, 0.08) + rng.gauss(0, 0.06)
    wide, narrow = cell.uniform(0.05, 0.12), cell.uniform(0.02, 0.05)
    return with_fit(case, fit, (fit - wide, fit + wide), (fit - narrow, fit + narrow))


def made_up(find: Callable[[Case], WeightFit] = mixed, leagues: int = 40) -> WeightResults:
    """Results of the whole design, with a found fit for every league and size."""
    sizes = Sizes(leagues=leagues)
    looks = []
    for world in WORLDS:
        for weight in TRUE_WEIGHTS:
            for league in range(leagues):
                for size in sizes.matches:
                    case = Case(world.name, weight, size, league)
                    found = find(case)
                    rng = random.Random(f"slopes {case.world} {weight} {size}")
                    by_date = None
                    if found.by_date is not None and found.by_date.low > 0.5:
                        by_date = round(found.fit, 2)
                    looks.append(
                        Look(
                            world=world.name,
                            weight=weight,
                            league=league,
                            size=size,
                            found=found,
                            offered_by_date=by_date,
                            weaker=rng.uniform(0.2, 0.9) + league / 1000,
                            stronger=rng.uniform(0.2, 0.9) + league / 700,
                        )
                    )
    return WeightResults(SMALL_SEED, sizes, WORLDS, TRUE_WEIGHTS, tuple(looks))


def only_offers(offers: Callable[[Case], bool], leagues: int = 200) -> WeightResults:
    """A value is offered exactly where the case says so, and every fit is a little off.

    The date interval would offer one everywhere, so a rate that reads it is another one.
    """

    def find(case: Case) -> WeightFit:
        fit = case.truth + 0.001 * (case.league % 5 - 2)
        low = 0.505 if offers(case) else 0.4
        # An offer needs a value above 0.5, also where the true weight is 0.5.
        found = with_fit(case, fit, (low, 0.8), (0.51, 0.7))
        return replace(found, offered=max(0.51, round(fit, 2))) if offers(case) else found

    return made_up(find, leagues)
