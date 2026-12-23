# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ratings that are all equal say nothing about the order, so they correlate 0 with it."""

import random
from collections.abc import Callable
from dataclasses import replace

import pytest
from small import SMALL_BEHAVIOR

from open_evaluation.baselines import DEFAULT_ELO, Pool
from open_evaluation.glicko2 import DEFAULT_GLICKO2
from open_evaluation.simulations import behavior
from open_evaluation.simulations.behavior import (
    SYSTEMS,
    BehaviorSizes,
    replicate_isolation,
    replicate_recovery,
    run_recovery,
)
from open_evaluation.simulations.league import START, League, Slot, names, play_league
from open_evaluation.simulations.rating import DEFAULTS, LiveEngine
from open_evaluation.trueskill import DEFAULT_TRUESKILL

ONE_NIGHT = BehaviorSizes(pool_sizes=(16,), recovery_nights=1)
POOLS = {
    "elo": DEFAULT_ELO.start(START),
    "glicko2": DEFAULT_GLICKO2.start(START),
    "trueskill": DEFAULT_TRUESKILL.start(START),
}


class EqualEngine(LiveEngine):
    def rating(self, player: str) -> float:
        return 3.5


def equal(ratings: Callable[[Pool], dict[str, float]]) -> Callable[[Pool], dict[str, float]]:
    return lambda pool: dict.fromkeys(ratings(pool), 1.0)


def test_a_simulated_night_can_leave_every_rating_equal() -> None:
    result = run_recovery(229, 20, BehaviorSizes(pool_sizes=(8,)))
    assert result.rows


@pytest.mark.parametrize("system", SYSTEMS)
def test_a_system_with_equal_ratings_counts_as_0(
    system: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    usual = replicate_recovery(0, 0, ONE_NIGHT, DEFAULTS)
    variant = DEFAULTS
    if system == "engine":
        variant = replace(DEFAULTS, engine=EqualEngine)
    else:
        kind = type(POOLS[system])
        monkeypatch.setattr(kind, "ratings", equal(kind.ratings))
    found = replicate_recovery(0, 0, ONE_NIGHT, variant)
    assert found == usual | {(16, system, 4): (0.0, 0.0)}


def test_twelve_players_who_all_win_once_and_lose_once_count_as_0(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    players = names("H", 12, digits=3)
    night = []
    for court in range(3):
        one, two, three, four = players[4 * court : 4 * court + 4]
        for number, score in enumerate([(11, 5), (5, 11)]):
            night.append(Slot((one, two), (three, four), 2 * court + number, games=(score,)))
    skill = {player: 3.0 + index / 10 for index, player in enumerate(players)}
    league = play_league(random.Random(0), [night], skill)

    def by_hand(*args: object) -> League:
        return league

    monkeypatch.setattr(behavior, "recovery_league", by_hand)
    sizes = BehaviorSizes(pool_sizes=(12,), recovery_nights=1)
    found = replicate_recovery(0, 0, sizes, DEFAULTS)
    # Glicko-2 rates the games of a period together, so their order does not matter.
    assert found[12, "glicko2", 4] == (0.0, 0.0)
    # Elo rates them one by one, and the last winners are ahead.
    assert found[12, "elo", 4] != (0.0, 0.0)


def test_two_pools_with_equal_ratings_count_as_0() -> None:
    variant = replace(DEFAULTS, engine=EqualEngine)
    for run in replicate_isolation(0, 0, SMALL_BEHAVIOR, variant).values():
        assert (run.spearman_phase1, run.spearman_end) == (0.0, 0.0)
