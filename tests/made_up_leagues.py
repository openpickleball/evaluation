# SPDX-License-Identifier: AGPL-3.0-or-later
"""Made-up matches in which the points follow a chosen weight of the weaker player."""

import random
from collections.abc import Sequence

from open_engine import Match

from conftest import engine_match

PLAYERS = 24
COURTS = PLAYERS // 4
ROUNDS = 3


def _points(share: float) -> tuple[int, int]:
    """The game to 11 whose share of the points is nearest to this one."""
    if share < 0.5:
        a, b = _points(1 - share)
        return b, a
    return 11, min(9, round(11 * (1 - share) / share))


def _rating(skills: Sequence[float], w: float) -> float:
    return w * min(skills) + (1 - w) * max(skills)


def league(w: float, nights: int, *, seed: int = 7, fixed: bool = False) -> list[Match]:
    """Eighteen matches a night, a week apart. Partners change unless they are fixed."""
    rng = random.Random(seed)
    skill = {number: rng.uniform(3.0, 4.2) for number in range(1, PLAYERS + 1)}
    matches: list[Match] = []
    for night in range(nights):
        for _ in range(ROUNDS):
            pairs = [(number, number + 1) for number in range(1, PLAYERS, 2)]
            if not fixed:
                order = rng.sample(sorted(skill), PLAYERS)
                pairs = list(zip(order[::2], order[1::2], strict=True))
            rng.shuffle(pairs)
            for a, b in zip(pairs[::2], pairs[1::2], strict=True):
                form = rng.gauss(0, 0.05)  # what the skills do not explain
                gap = _rating([skill[n] for n in a], w) - _rating([skill[n] for n in b], w) + form
                games = (_points(1 / (1 + 10**-gap)),)
                number = len(matches) + 1
                matches.append(engine_match(number, day=7 * night, a=a, b=b, games=games))
    return matches
