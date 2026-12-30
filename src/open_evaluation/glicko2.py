# SPDX-License-Identifier: AGPL-3.0-or-later
"""Glicko-2 for singles and doubles: METHOD.md section 6.

The update follows Glickman, "Example of the Glicko-2 system", steps 3 to 8. A
team is one composite player with the mean mu and the mean phi of its players
(Williams, "Abstracting Glicko-2 for Team Games"). In singles that is the player.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from itertools import product

from open_engine import Match

from . import OpenEvalError
from .baselines import Pool, team_a_won

SCALE = 173.7178  # rating points in one Glicko-2 unit
START = 1500.0
INITIAL_VOLATILITY = 0.06
# The largest g * (mu - opponent's mu) this code was checked on, about 5,200 rating points.
MAX_GAP = 30.0
_TOLERANCE = 0.000001
_MAX_ITERATIONS = 10_000

type Team = tuple[float, float]  # mu and phi
type Game = tuple[float, float, float]  # the opponent's mu and phi, and 1 for a win or 0


@dataclass(frozen=True)
class Rating:
    """A player's rating, deviation and volatility in Glicko-2 units."""

    mu: float
    phi: float
    sigma: float


@dataclass(frozen=True)
class Glicko2Settings:
    tau: float
    initial_rd: float  # in rating points
    period_days: int

    def start(self, first_day: date) -> Pool:
        return _Glicko2Pool(self, first_day)


DEFAULT_GLICKO2 = Glicko2Settings(tau=0.5, initial_rd=350, period_days=7)
GLICKO2_GRID = tuple(
    Glicko2Settings(*values)
    for values in product((0.3, 0.5, 0.7, 0.9, 1.2), (150, 250, 350), (7, 14, 28))
)


def _g(phi: float) -> float:
    return 1 / math.sqrt(1 + 3 * phi * phi / (math.pi * math.pi))


def _logistic(x: float) -> float:
    if x >= 0:
        return 1 / (1 + math.exp(-x))
    # The same value, without an overflow far below zero.
    return math.exp(x) / (1 + math.exp(x))


def _new_volatility(rating: Rating, delta: float, v: float, tau: float) -> float:
    """Step 5, by the Illinois algorithm."""
    start = math.log(rating.sigma * rating.sigma)
    phi2 = rating.phi * rating.phi
    excess = delta * delta - phi2 - v

    def f(x: float) -> float:
        ex = math.exp(x)
        return ex * (excess - ex) / (2 * (phi2 + v + ex) ** 2) - (x - start) / (tau * tau)

    a = start
    if excess > 0:
        b = math.log(excess)
    else:
        steps = 1
        while f(start - steps * tau) < 0:
            steps += 1
        b = start - steps * tau
    f_a, f_b = f(a), f(b)
    for _ in range(_MAX_ITERATIONS):
        if abs(b - a) <= _TOLERANCE:
            return math.exp(a / 2)
        c = a + (a - b) * f_a / (f_b - f_a)
        f_c = f(c)
        if f_c * f_b <= 0:
            a, f_a = b, f_b
        else:
            f_a /= 2
        b, f_b = c, f_c
    raise OpenEvalError("the Glicko-2 volatility did not converge")


def update(rating: Rating, games: Sequence[Game], tau: float) -> Rating:
    """A player's rating after one rating period with these games.

    Without games only phi grows. A game beyond MAX_GAP that the favourite won
    adds nothing, which is its limit. One that the favourite lost is refused,
    because this code was not checked there and no real league comes near it.
    """
    information = 0.0
    surprise = 0.0
    for mu, phi, score in games:
        g = _g(phi)
        gap = g * (rating.mu - mu)
        if abs(gap) > MAX_GAP:
            if score != float(gap > 0):
                raise OpenEvalError(f"a Glicko-2 upset at a gap of {gap:.1f}, beyond {MAX_GAP:g}")
            continue
        expected = _logistic(gap)
        information += g * g * expected * (1 - expected)
        surprise += g * (score - expected)
    if information == 0.0:
        return replace(rating, phi=math.sqrt(rating.phi * rating.phi + rating.sigma * rating.sigma))
    v = 1 / information
    sigma = _new_volatility(rating, v * surprise, v, tau)
    phi = 1 / math.sqrt(1 / (rating.phi * rating.phi + sigma * sigma) + information)
    return Rating(rating.mu + phi * phi * surprise, phi, sigma)


def team_rating(players: Sequence[Rating]) -> Team:
    return (
        sum(player.mu for player in players) / len(players),
        sum(player.phi for player in players) / len(players),
    )


def win_probability(team_a: Team, team_b: Team) -> float:
    (mu_a, phi_a), (mu_b, phi_b) = team_a, team_b
    return _logistic(_g(math.sqrt(phi_a * phi_a + phi_b * phi_b)) * (mu_a - mu_b))


class _Glicko2Pool:
    """The ratings at the start of the current rating period, and the period's games so far."""

    def __init__(self, settings: Glicko2Settings, first_day: date) -> None:
        self._settings = settings
        self._first_day = first_day
        self._period = 0
        self._ratings: dict[str, Rating] = {}
        self._last_period: dict[str, int] = {}
        self._games: dict[str, list[Game]] = {}

    def predict_and_update(self, match: Match) -> float:
        period = (match.played_on - self._first_day).days // self._settings.period_days
        if period != self._period:
            for player, games in self._games.items():
                self._ratings[player] = update(self._ratings[player], games, self._settings.tau)
            self._games = {}
            self._period = period
        for player in match.team_a + match.team_b:
            if player not in self._games:
                self._enter_period(player)
        team_a = team_rating([self._ratings[player] for player in match.team_a])
        team_b = team_rating([self._ratings[player] for player in match.team_b])
        won = float(team_a_won(match))
        for player in match.team_a:
            self._games[player].append((*team_b, won))
        for player in match.team_b:
            self._games[player].append((*team_a, 1 - won))
        return win_probability(team_a, team_b)

    def ratings(self) -> dict[str, float]:
        """In rating points, with the games of the open period counted but not applied."""
        tau = self._settings.tau
        current = {
            player: update(rating, self._games[player], tau) if player in self._games else rating
            for player, rating in self._ratings.items()
        }
        return {player: START + SCALE * rating.mu for player, rating in current.items()}

    def _enter_period(self, player: str) -> None:
        """Give a player a first rating, or the uncertainty of the periods they sat out."""
        rating = self._ratings.get(player)
        if rating is None:
            rating = Rating(0.0, self._settings.initial_rd / SCALE, INITIAL_VOLATILITY)
        else:
            missed = self._period - self._last_period[player] - 1
            added = missed * rating.sigma * rating.sigma
            rating = replace(rating, phi=math.sqrt(rating.phi * rating.phi + added))
        self._ratings[player] = rating
        self._last_period[player] = self._period
        self._games[player] = []
