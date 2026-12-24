# SPDX-License-Identifier: AGPL-3.0-or-later
"""The exact expected share of a match's points, for the diagnostic of METHOD.md section 11.

It differs from the chance to win a point, because a game stops when a team has won it.
"""

from collections import defaultdict
from functools import lru_cache
from math import comb

from open_engine import Match

_NO_CHANCE = 1e-17  # a level score this unlikely is not played on


def expected_match_share(p_point: float, match: Match) -> float:
    """The mean of A / (A + B) when team A wins each point of the match with this chance."""
    rules = match.game_format
    if rules.win_by not in (1, 2):
        raise ValueError("the share is only known for games with win by 1 or 2")
    return _share(p_point, rules.points_to, rules.win_by, rules.cap, match.best_of)


@lru_cache(maxsize=4096)
def _share(p: float, points_to: int, win_by: int, cap: int | None, best_of: int) -> float:
    """Play the series game by game.

    Matches with the same games won and the same number of points so far are kept
    together: their chance, and their chance times team A's mean points. That is
    enough, because the share is team A's points over a total that they have in common.
    """
    games = _final_scores(p, points_to, win_by, cap)
    need = best_of // 2 + 1
    share = 0.0
    live = {(0, 0, 0): (1.0, 0.0)}
    while live:
        after: defaultdict[tuple[int, int, int], tuple[float, float]] = defaultdict(
            lambda: (0.0, 0.0)
        )
        for (won_a, won_b, total), (chance, points) in live.items():
            for a, b, game_chance in games:
                both = chance * game_chance
                points_a = points * game_chance + both * a
                games_a, games_b = won_a + (a > b), won_b + (b > a)
                if need in (games_a, games_b):
                    share += points_a / (total + a + b)
                else:
                    state = (games_a, games_b, total + a + b)
                    before = after[state]
                    after[state] = (before[0] + both, before[1] + points_a)
        live = after
    return share


def _final_scores(
    p: float, points_to: int, win_by: int, cap: int | None
) -> list[tuple[int, int, float]]:
    """Every final score of a game to points_to, win by 1 or 2, with its chance.

    A cap is above points_to, so with win by 1 no game reaches it.
    """
    q = 1 - p
    found = []
    # The winner takes the last point, so the loser's points fall anywhere before it.
    for loser in range(points_to - win_by + 1):
        orders = comb(points_to - 1 + loser, loser)
        found.append((points_to, loser, orders * p**points_to * q**loser))
        found.append((loser, points_to, orders * q**points_to * p**loser))
    if win_by == 1:
        return found
    # From one point each short of the target, a team must win two points in a row.
    level = points_to - 1
    chance = comb(2 * level, level) * (p * q) ** level
    while chance > _NO_CHANCE:
        if cap == level + 1:
            # The cap ends the game, whatever the margin.
            found.append((cap, level, chance * p))
            found.append((level, cap, chance * q))
            break
        found.append((level + 2, level, chance * p * p))
        found.append((level, level + 2, chance * q * q))
        chance *= 2 * p * q
        level += 1
    return found
