# SPDX-License-Identifier: AGPL-3.0-or-later
import math
from dataclasses import replace

import pytest

from conftest import DAY, engine_match, match_id, player
from open_evaluation import OpenEvalError
from open_evaluation.baselines import probabilities
from open_evaluation.glicko2 import (
    DEFAULT_GLICKO2,
    GLICKO2_GRID,
    MAX_GAP,
    SCALE,
    Glicko2Settings,
    Rating,
    team_rating,
    update,
    win_probability,
)

NEW = Rating(mu=0.0, phi=350 / SCALE, sigma=0.06)


def after_one_match() -> tuple[Rating, Rating]:
    """A winner and a loser of a first match between four new players."""
    return update(NEW, [(0.0, NEW.phi, 1.0)], tau=0.5), update(NEW, [(0.0, NEW.phi, 0.0)], tau=0.5)


def idle(rating: Rating, periods: int) -> Rating:
    return replace(rating, phi=math.sqrt(rating.phi**2 + periods * rating.sigma**2))


def chance(winner: Rating, loser: Rating) -> float:
    return win_probability((winner.mu, winner.phi), (loser.mu, loser.phi))


def test_glickmans_worked_example() -> None:
    games = [
        ((rating - 1500) / SCALE, rd / SCALE, score)
        for rating, rd, score in ((1400, 30, 1.0), (1550, 100, 0.0), (1700, 300, 0.0))
    ]
    new = update(Rating(mu=0.0, phi=200 / SCALE, sigma=0.06), games, tau=0.5)
    assert new.mu == pytest.approx(-0.2069, abs=5e-5)
    assert new.phi == pytest.approx(0.8722, abs=5e-5)
    assert new.sigma == pytest.approx(0.05999, abs=1e-5)
    # The example rounds mu before it converts, which gives 1464.06.
    assert 1500 + SCALE * new.mu == pytest.approx(1464.06, abs=0.01)
    assert SCALE * new.phi == pytest.approx(151.52, abs=0.005)


def test_a_period_without_games_only_adds_uncertainty() -> None:
    rating = Rating(mu=0.3, phi=0.5, sigma=0.06)
    grown = update(rating, [], tau=0.5)
    assert (grown.mu, grown.sigma) == (rating.mu, rating.sigma)
    assert grown.phi == pytest.approx(math.sqrt(0.5**2 + 0.06**2))


def test_the_win_probability_uses_both_deviations() -> None:
    g = 1 / math.sqrt(1 + 3 * (0.8**2 + 0.3**2) / math.pi**2)
    strong, weak = (0.4, 0.8), (-0.2, 0.3)
    assert win_probability(strong, weak) == pytest.approx(1 / (1 + math.exp(-g * 0.6)))
    assert win_probability(strong, weak) + win_probability(weak, strong) == pytest.approx(1)
    assert win_probability((1e4, 0.1), (-1e4, 0.1)) == pytest.approx(1)
    assert win_probability((-1e4, 0.1), (1e4, 0.1)) == pytest.approx(0)


def test_a_team_is_the_mean_of_its_players() -> None:
    team = team_rating([Rating(0.2, 0.4, 0.06), Rating(0.6, 1.0, 0.06)])
    assert team == pytest.approx((0.4, 0.7))


def test_matches_of_one_period_share_the_ratings_it_started_with() -> None:
    ledger = [engine_match(1, day=0), engine_match(2, day=6), engine_match(3, day=7)]
    found = probabilities(ledger[:2], DEFAULT_GLICKO2)
    assert found == {match_id(1): 0.5, match_id(2): 0.5}
    winner, loser = after_one_match()
    found = probabilities([ledger[0], ledger[2]], DEFAULT_GLICKO2)
    assert found[match_id(3)] == pytest.approx(chance(winner, loser))


def test_the_periods_count_from_the_first_day() -> None:
    pool = DEFAULT_GLICKO2.start(DAY)
    # Days 5 and 8 are in the first and the second week after DAY.
    assert pool.predict_and_update(engine_match(1, day=5)) == 0.5
    assert pool.predict_and_update(engine_match(2, day=8)) > 0.5


def test_the_ratings_of_a_pool_count_the_games_of_an_open_period() -> None:
    pool = DEFAULT_GLICKO2.start(DAY)
    pool.predict_and_update(engine_match(1))
    winner, loser = after_one_match()
    points = {1500 + SCALE * winner.mu: (1, 2), 1500 + SCALE * loser.mu: (3, 4)}
    expected = {player(one): rating for rating, team in points.items() for one in team}
    assert pool.ratings() == pytest.approx(expected)
    # Reading them ends no period: the next match still sees four new players.
    assert pool.predict_and_update(engine_match(2)) == 0.5
    pool.predict_and_update(engine_match(3, day=7))
    assert pool.ratings().keys() == expected.keys()


def test_a_player_who_sits_out_becomes_less_certain() -> None:
    others = {"a": (5, 6), "b": (7, 8)}
    ledger = [
        engine_match(1, day=0),
        engine_match(2, day=1, **others),
        engine_match(3, day=2, **others),
        engine_match(4, day=3),
    ]
    winner, loser = after_one_match()
    found = probabilities(ledger, replace(DEFAULT_GLICKO2, period_days=1))
    assert found[match_id(4)] == pytest.approx(chance(idle(winner, 2), idle(loser, 2)))


def at_gap(gap: float) -> float:
    """The opponent's mu that makes g * (0 - mu) equal to gap at a deviation of 0.1."""
    return -gap * math.sqrt(1 + 3 * 0.1**2 / math.pi**2)


@pytest.mark.parametrize("side", [1.0, -1.0])
def test_an_expected_result_beyond_the_gap_bound_adds_nothing(side: float) -> None:
    rating = Rating(mu=0.0, phi=0.8, sigma=0.06)
    extreme = (at_gap(side * (MAX_GAP + 1)), 0.1, float(side > 0))
    ordinary = (0.5, 0.4, 1.0)
    assert update(rating, [extreme], tau=0.5) == update(rating, [], tau=0.5)
    assert update(rating, [extreme, ordinary], tau=0.5) == update(rating, [ordinary], tau=0.5)


@pytest.mark.parametrize("side", [1.0, -1.0])
def test_an_upset_beyond_the_gap_bound_is_refused(side: float) -> None:
    upset = (at_gap(side * (MAX_GAP + 1)), 0.1, float(side < 0))
    with pytest.raises(OpenEvalError, match="upset"):
        update(Rating(mu=0.0, phi=0.8, sigma=0.06), [upset], tau=0.5)


@pytest.mark.parametrize("side", [1.0, -1.0])
@pytest.mark.parametrize("score", [0.0, 1.0])
def test_a_gap_just_under_the_bound_stays_finite(side: float, score: float) -> None:
    games = [(at_gap(side * MAX_GAP * 0.999), 0.1, score)] * 3
    new = update(Rating(mu=0.0, phi=2.0, sigma=0.06), games, tau=1.2)
    assert math.isfinite(new.mu)
    assert 0 < new.phi < math.inf
    assert 0 < new.sigma < math.inf


def test_the_settings() -> None:
    assert DEFAULT_GLICKO2 == Glicko2Settings(tau=0.5, initial_rd=350, period_days=7)
    assert GLICKO2_GRID == tuple(
        Glicko2Settings(tau, initial_rd, period_days)
        for tau in (0.3, 0.5, 0.7, 0.9, 1.2)
        for initial_rd in (150, 250, 350)
        for period_days in (7, 14, 28)
    )
