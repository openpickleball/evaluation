# SPDX-License-Identifier: AGPL-3.0-or-later
import math

import pytest

from conftest import DAY, engine_match, match_id, player
from open_evaluation.baselines import probabilities
from open_evaluation.trueskill import (
    BETA,
    DEFAULT_TRUESKILL,
    TAU,
    TRUESKILL_GRID,
    TrueSkillSettings,
    rate,
    v_win,
    w_win,
    win_probability,
)

NEW = (25.0, 25 / 3)


def cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2))


def test_an_even_match_by_hand() -> None:
    # With t = 0, v is sqrt(2 / pi) and w is v squared.
    mu, sigma = NEW
    c = math.sqrt(4 * BETA**2 + 4 * sigma**2)
    v = math.sqrt(2 / math.pi)
    new_sigma = sigma * math.sqrt(1 - (sigma / c * v) ** 2)
    winners, losers = rate([NEW, NEW], [NEW, NEW], beta=BETA)
    assert winners == [pytest.approx((mu + sigma**2 / c * v, new_sigma))] * 2
    assert losers == [pytest.approx((mu - sigma**2 / c * v, new_sigma))] * 2


def test_the_win_probability_by_hand() -> None:
    strong = [(30.0, 3.0), (20.0, 5.0)]
    weak = [(24.0, 4.0), (22.0, 6.0)]
    c = math.sqrt(4 * BETA**2 + 9 + 25 + 16 + 36)
    assert win_probability(strong, weak, beta=BETA) == pytest.approx(cdf(4 / c))
    assert win_probability(weak, strong, beta=BETA) == pytest.approx(cdf(-4 / c))


def test_v_is_the_ratio_of_density_to_probability() -> None:
    for t in (-25.0, -10.0, -1.0, 0.0, 2.0):
        density = math.exp(-t * t / 2) / math.sqrt(2 * math.pi)
        assert v_win(t) == pytest.approx(density / cdf(t), rel=1e-12)
        assert w_win(t) == pytest.approx(v_win(t) * (v_win(t) + t))


def test_v_and_w_stay_finite_where_the_ratio_underflows() -> None:
    # Far below zero, v(t) approaches -t + 1 / -t.
    assert v_win(-40.0) == pytest.approx(40 + 1 / 40, rel=1e-5)
    # The two ways to compute v meet at -30.
    assert v_win(math.nextafter(-30, -31)) == pytest.approx(v_win(-30.0), rel=1e-12)
    for t in (-1e6, -1e3, -38.0, 40.0, 1e6):
        assert 0 <= v_win(t) < math.inf
        assert 0 <= w_win(t) <= 1


def test_an_extreme_upset_stays_finite() -> None:
    weak, strong = [(-1e4, 1.0)] * 2, [(1e4, 1.0)] * 2
    assert win_probability(weak, strong, beta=BETA) == 0.0
    for team in rate(weak, strong, beta=BETA):
        for mu, sigma in team:
            assert math.isfinite(mu)
            assert 0 < sigma < math.inf


@pytest.mark.parametrize("a_wins", [True, False])
def test_tau_is_added_before_every_match(a_wins: bool) -> None:
    settings = TrueSkillSettings(beta=BETA, tau=2.0)

    def grown(team: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [(mu, math.sqrt(sigma**2 + 2.0**2)) for mu, sigma in team]

    winners, losers = rate(grown([NEW, NEW]), grown([NEW, NEW]), beta=BETA)
    expected = win_probability(grown(winners), grown(losers), beta=BETA)
    first = engine_match(1, games=((11, 5),) if a_wins else ((5, 11),))
    found = probabilities([first, engine_match(2, day=1)], settings)
    assert found[match_id(1)] == 0.5
    assert found[match_id(2)] == pytest.approx(expected if a_wins else 1 - expected)


def test_the_ratings_of_a_pool_are_the_means() -> None:
    pool = TrueSkillSettings(BETA, tau=0).start(DAY)
    pool.predict_and_update(engine_match(1))
    winners, losers = rate([NEW, NEW], [NEW, NEW], beta=BETA)
    assert pool.ratings() == {
        player(1): winners[0][0],
        player(2): winners[1][0],
        player(3): losers[0][0],
        player(4): losers[1][0],
    }


def test_the_settings() -> None:
    assert (BETA, TAU) == (25 / 6, 25 / 300)
    assert DEFAULT_TRUESKILL == TrueSkillSettings(BETA, TAU)
    assert TRUESKILL_GRID == tuple(
        TrueSkillSettings(beta * BETA, tau * TAU)
        for beta in (0.5, 0.75, 1, 1.5, 2)
        for tau in (0, 0.5, 1, 2, 4)
    )
