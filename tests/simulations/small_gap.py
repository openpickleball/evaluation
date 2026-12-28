# SPDX-License-Identifier: AGPL-3.0-or-later
"""Results of the study of a rating gap: of a tiny run, and made up for every cell."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cache

from open_evaluation.intervals import Interval
from open_evaluation.rating_gap import GapReading, read_rule
from open_evaluation.simulations.gap_leagues import CELLS, GapCell
from open_evaluation.simulations.gap_study import GapResults, Look, run_rating_gap
from open_evaluation.simulations.weight_study import Sizes

SMALL_SEED = 7
SMALL_SIZES = Sizes(leagues=2, matches=(20, 60))
# Mixed courts, groups by rating, both cells by own estimates, and form.
FEW_CELLS = tuple(replace(CELLS[at], players=48, present=24) for at in (1, 6, 12, 13, 16))


@cache
def small_gap() -> GapResults:
    """A run in this process."""
    return run_rating_gap(SMALL_SEED, SMALL_SIZES, 1, FEW_CELLS)


@dataclass(frozen=True)
class Case:
    """Which league at which size a made-up row is for. The number is that of the plan's table."""

    number: int
    cell: GapCell
    size: int
    league: int

    @property
    def last(self) -> bool:
        return self.size == 7500


@dataclass(frozen=True)
class Made:
    """What a made-up league finds, as errors. None for no result."""

    error: float | None = 0.0
    width: float = 0.10
    check: float | None = 0.0
    players: int = 480


def fine(case: Case) -> Made:
    """Everything as one would wish: small errors, and a check that blocks own estimates."""
    spread = 0.001 * (case.league % 5 - 2)
    return Made(0.2 + spread if case.number in (13, 14) else spread)


truth_of = cache(lambda cell: cell.true_share)


def look_of(case: Case, made: Made) -> Look:
    truth = truth_of(case.cell)
    main = None
    if made.error is not None:
        share = truth + made.error
        main = Interval(share, share - made.width / 2, share + made.width / 2)
    check = None if made.check is None else truth + made.check
    return Look(
        cell=case.cell.name,
        league=case.league,
        size=case.size,
        reading=GapReading(
            players=made.players,
            usable=case.size,
            main=main,
            check=check,
            outcome=read_rule(made.players, case.size, main, check),
        ),
        direct=truth - 0.1,
        by_match=None if made.error is None else truth + made.error + 0.03,
    )


def made_up(find: Callable[[Case], Made] = fine, leagues: int = 200) -> GapResults:
    """Results of the whole design."""
    sizes = Sizes(leagues, (2500, 7500))
    looks = []
    for number, cell in enumerate(CELLS, 1):
        for league in range(leagues):
            for size in sizes.matches:
                case = Case(number, cell, size, league)
                looks.append(look_of(case, find(case)))
    return GapResults(SMALL_SEED, sizes, CELLS, tuple(looks))


def but(change: Callable[[Case, Made], Made | None]) -> Callable[[Case], Made]:
    """What fine finds, except where the change gives something else."""

    def find(case: Case) -> Made:
        usual = fine(case)
        return change(case, usual) or usual

    return find
