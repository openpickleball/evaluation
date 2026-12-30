# SPDX-License-Identifier: AGPL-3.0-or-later
"""Elo, the simple rows, and what every rating baseline shares: METHOD.md section 6."""

from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol

from open_engine import Config, Match, RatingFormat, calibrate_win_probability, ledger_order

from .eligibility import DOUBLES_FAMILY, SIDE_OUT_DOUBLES, Group, eligible
from .metrics import brier, mean_of

MIN_TUNING_MATCHES = 400
CALIBRATION_GRID = tuple(step / 20 for step in range(4, 61))  # 0.20 to 3.00
COIN_FLIP = 0.5
ELO_START = 1500.0


class Pool(Protocol):
    """The ratings of one rating format under one system."""

    def predict_and_update(self, match: Match) -> float:
        """Team A's win probability before the match, which is then rated."""
        ...

    def ratings(self) -> dict[str, float]:
        """The current rating of every player rated so far."""
        ...


class Settings(Protocol):
    """The settings of a system."""

    def start(self, first_day: date) -> Pool:
        """An empty pool. first_day is where any rating periods are counted from."""
        ...


@dataclass(frozen=True)
class FittedBaseline[S: Settings]:
    """A baseline's settings, the a of its win calibration, and whether a history chose them."""

    settings: S
    a: float
    tuned: bool


@dataclass(frozen=True)
class EloSettings:
    k: float

    def start(self, first_day: date) -> Pool:
        return _EloPool(self.k)


class _EloPool:
    """Elo with a team rated as the mean of its players."""

    def __init__(self, k: float) -> None:
        self._k = k
        self._ratings: defaultdict[str, float] = defaultdict(lambda: ELO_START)

    def predict_and_update(self, match: Match) -> float:
        ratings = self._ratings
        rating_a = sum(ratings[player] for player in match.team_a) / len(match.team_a)
        rating_b = sum(ratings[player] for player in match.team_b) / len(match.team_b)
        chance = 1 / (1 + 10 ** ((rating_b - rating_a) / 400))
        change = self._k * (team_a_won(match) - chance)
        for player in match.team_a:
            ratings[player] += change
        for player in match.team_b:
            ratings[player] -= change
        return chance

    def ratings(self) -> dict[str, float]:
        return dict(self._ratings)


# Every grid is in the order that settles a tie: the first of equal settings wins.
ELO_GRID = tuple(EloSettings(k) for k in (8, 12, 16, 20, 24, 32, 40, 48, 64, 80, 96, 128, 160))
DEFAULT_ELO = EloSettings(32)


def team_a_won(match: Match) -> bool:
    return 2 * sum(points_a > points_b for points_a, points_b in match.games) > len(match.games)


def higher_rated(expected: float) -> float:
    """A hard call from the engine's expected point share for team A."""
    return COIN_FLIP if expected == 0.5 else float(expected > 0.5)


def probabilities(
    ledger: Iterable[Match],
    settings: Settings,
    formats: Collection[RatingFormat] = DOUBLES_FAMILY,
) -> dict[str, float]:
    """Team A's win probability before each match of these rating formats, by match id.

    They are a whole family: every doubles format, or singles. Each rating format has its own
    pool, as in the engine, and a category match also updates overall doubles. Matches of the
    other family are skipped, because no rating of this one depends on them. So the pools start
    at the first match of the family, and never at an earlier one of the other.
    """
    matches = sorted(
        (match for match in ledger if match.rating_format in formats), key=ledger_order
    )
    pools: dict[RatingFormat, Pool] = {}

    def play(match: Match, rating_format: RatingFormat) -> float:
        if rating_format not in pools:
            pools[rating_format] = settings.start(matches[0].played_on)
        return pools[rating_format].predict_and_update(match)

    found: dict[str, float] = {}
    for match in matches:
        found[match.match_id] = play(match, match.rating_format)
        if match.rating_format.parent is not None:
            play(match, match.rating_format.parent)
    return found


def fit[S: Settings](
    history: Sequence[Match],
    cfg: Config,
    grid: Sequence[S],
    default: S,
    group: Group = SIDE_OUT_DOUBLES,
) -> FittedBaseline[S]:
    """The grid's setting with the lowest Brier score on the history, then the best a for it.

    Only the group's own matches are scored. The ratings behind them move with every match of
    its rating formats, under either scoring.

    The history is every match dated on or before the lock date. With too few
    eligible ones the default stays, uncalibrated, because a fit would follow noise.
    """
    scored = eligible(history, cfg, group=group)
    if len(scored) < MIN_TUNING_MATCHES:
        return FittedBaseline(default, a=1.0, tuned=False)
    won = [team_a_won(match) for match in scored]

    def predicted(settings: S) -> list[float]:
        found = probabilities(history, settings, group.formats)
        return [found[match.match_id] for match in scored]

    # min keeps the first of equal scores.
    best = min(grid, key=lambda settings: mean_of(brier, predicted(settings), won))
    chances = predicted(best)

    def calibrated_score(a: float) -> float:
        return mean_of(brier, [calibrate_win_probability(p, a) for p in chances], won)

    return FittedBaseline(best, a=min(CALIBRATION_GRID, key=calibrated_score), tuned=True)
