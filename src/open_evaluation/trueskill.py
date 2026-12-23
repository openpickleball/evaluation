# SPDX-License-Identifier: AGPL-3.0-or-later
"""TrueSkill for two teams, without draws: METHOD.md section 6.

Herbrich, Minka and Graepel, "TrueSkill: A Bayesian Skill Rating System". A team
performs as the sum of its players, so with two teams the update has a closed form.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from itertools import product

from open_engine import Match

from .baselines import Pool, team_a_won

START_MU = 25.0
START_SIGMA = 25 / 3
BETA = 25 / 6
TAU = 25 / 300
_FRACTION_BELOW = -30.0
_FRACTION_TERMS = 60

type Skill = tuple[float, float]  # mu and sigma


@dataclass(frozen=True)
class TrueSkillSettings:
    beta: float
    tau: float

    def start(self, first_day: date) -> Pool:
        return _TrueSkillPool(self)


DEFAULT_TRUESKILL = TrueSkillSettings(BETA, TAU)
TRUESKILL_GRID = tuple(
    TrueSkillSettings(beta * BETA, tau * TAU)
    for beta, tau in product((0.5, 0.75, 1, 1.5, 2), (0, 0.5, 1, 2, 4))
)


def _cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2))


def v_win(t: float) -> float:
    """The normal density over the normal probability at t.

    Both underflow far below zero, so there it is the continued fraction
    x + 1 / (x + 2 / (x + 3 / ...)) with x = -t.
    """
    if t >= _FRACTION_BELOW:
        return math.exp(-t * t / 2) / math.sqrt(2 * math.pi) / _cdf(t)
    fraction = -t
    for term in range(_FRACTION_TERMS, 0, -1):
        fraction = -t + term / fraction
    return fraction


def w_win(t: float) -> float:
    v = v_win(t)
    # Rounding can leave the range at an extreme t.
    return min(1.0, max(0.0, v * (v + t)))


def _lead(team: Sequence[Skill], other: Sequence[Skill], beta: float) -> tuple[float, float]:
    """The team's expected lead in standard deviations, and that deviation."""
    skills = [*team, *other]
    c = math.sqrt(len(skills) * beta * beta + sum(sigma * sigma for _, sigma in skills))
    return (sum(mu for mu, _ in team) - sum(mu for mu, _ in other)) / c, c


def win_probability(team_a: Sequence[Skill], team_b: Sequence[Skill], beta: float) -> float:
    lead, _ = _lead(team_a, team_b, beta)
    return _cdf(lead)


def rate(
    winners: Sequence[Skill], losers: Sequence[Skill], beta: float
) -> tuple[list[Skill], list[Skill]]:
    """The skills of both teams after the match."""
    t, c = _lead(winners, losers, beta)
    v, w = v_win(t), w_win(t)

    def moved(team: Sequence[Skill], direction: int) -> list[Skill]:
        return [
            (
                mu + direction * sigma * sigma / c * v,
                math.sqrt(sigma * sigma * (1 - sigma * sigma / (c * c) * w)),
            )
            for mu, sigma in team
        ]

    return moved(winners, 1), moved(losers, -1)


class _TrueSkillPool:
    def __init__(self, settings: TrueSkillSettings) -> None:
        self._settings = settings
        self._skills: dict[str, Skill] = {}

    def predict_and_update(self, match: Match) -> float:
        beta = self._settings.beta
        team_a, team_b = self._before(match.team_a), self._before(match.team_b)
        if team_a_won(match):
            new_a, new_b = rate(team_a, team_b, beta)
        else:
            new_b, new_a = rate(team_b, team_a, beta)
        players = match.team_a + match.team_b
        self._skills.update(zip(players, new_a + new_b, strict=True))
        return win_probability(team_a, team_b, beta)

    def ratings(self) -> dict[str, float]:
        return {player: mu for player, (mu, _) in self._skills.items()}

    def _before(self, team: Sequence[str]) -> list[Skill]:
        """The team's skills with tau added, since a skill can change between matches."""
        tau = self._settings.tau
        skills = [self._skills.get(player, (START_MU, START_SIGMA)) for player in team]
        return [(mu, math.sqrt(sigma * sigma + tau * tau)) for mu, sigma in skills]
