# SPDX-License-Identifier: AGPL-3.0-or-later
"""The small scenario sizes of tests/parity/simulations-seed0.csv, and how it names a number."""

from collections.abc import Iterator
from dataclasses import fields, is_dataclass
from functools import cache

from open_engine import Match

from open_evaluation.simulations.behavior import BehaviorSizes
from open_evaluation.simulations.gaming import GamingSizes
from open_evaluation.simulations.suite import Results, Sizes, run

SMALL_BEHAVIOR = BehaviorSizes(
    pool_sizes=(16, 32),
    recovery_nights=3,
    established_nights=3,
    newcomer_nights=6,
    settle_window=8,
    drift_nights=14,
    isolation_nights=4,
    cross_rates=(0, 1, 4),
)
SMALL_GAMING = GamingSizes(
    carry_nights=4,
    lopsided_nights=5,
    lopsided_burn_in=2,
    sandbag_established=3,
    sandbag_tank=2,
    sandbag_after=4,
    farm_established=3,
    farm_nights=3,
    collusion_established=3,
    collusion_sizes=(4, 8),
    closed_established=3,
    closed_nights=3,
)


# A result that the original code did not have, so that the goldens cannot hold it.
ADDED = {"padding.lowest_variety"}


def leaves(value: object, path: str) -> Iterator[tuple[str, object]]:
    """Every value inside a result, named as in the goldens."""
    if is_dataclass(value):
        for field in fields(value):
            yield from leaves(getattr(value, field.name), f"{path}.{field.name}")
    elif path in ADDED:
        return
    elif isinstance(value, list | tuple):
        for index, item in enumerate(value):
            yield from leaves(item, f"{path}[{index}]")
    else:
        yield path, value


def players(match: Match) -> tuple[str, ...]:
    return match.team_a + match.team_b


SMALL_SIZES = Sizes(SMALL_BEHAVIOR, SMALL_GAMING)


@cache
def small_results() -> Results:
    """Every scenario at seed 0 with 2 replicates, in this process."""
    return run(0, 2, 1, SMALL_SIZES)
