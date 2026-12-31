# SPDX-License-Identifier: AGPL-3.0-or-later
"""One game under any rules, in the simple model of the simulated leagues."""

import random

from open_engine import GameFormat


def play_to(rng: random.Random, share: float, rules: GameFormat) -> tuple[int, int]:
    """Team A wins each point with chance share, until a team has won by enough."""
    score_a = score_b = 0
    while max(score_a, score_b) < rules.points_to or abs(score_a - score_b) < rules.win_by:
        if rng.random() < share:
            score_a += 1
        else:
            score_b += 1
    return score_a, score_b
