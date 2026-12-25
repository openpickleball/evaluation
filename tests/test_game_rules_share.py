# SPDX-License-Identifier: AGPL-3.0-or-later
"""The expected share of the points under every rule that an export can have."""

import time
from collections import defaultdict
from dataclasses import replace

import pytest
from open_engine import GameFormat, Match

from conftest import engine_match
from open_evaluation.game_share import expected_match_share

RULES = [
    GameFormat(points_to=points, win_by=win_by, cap=cap)
    for points, win_by, cap in (
        (3, 1, None),
        (3, 1, 4),
        (3, 2, None),
        (3, 2, 4),
        (3, 2, 5),
        (3, 2, 9),
        (11, 1, None),
        (11, 2, 12),
        (11, 2, 15),
    )
]


def match_with(rules: GameFormat, best_of: int = 1) -> Match:
    return replace(engine_match(1), game_format=rules, best_of=best_of, games=())


def over(rules: GameFormat, a: int, b: int) -> bool:
    """Whether a game ends at this score, as the engine's own check of a score has it."""
    high, low = max(a, b), min(a, b)
    return high == rules.cap or (high >= rules.points_to and high - low >= rules.win_by)


def played_out(p: float, rules: GameFormat, best_of: int) -> float:
    """The share by playing out every match point by point, until almost no chance is left."""
    need = best_of // 2 + 1
    share = 0.0
    live: dict[tuple[int, ...], float] = {(0, 0, 0, 0, 0, 0): 1.0}
    while sum(live.values()) > 1e-13:
        after: defaultdict[tuple[int, ...], float] = defaultdict(float)
        for (won_a, won_b, sum_a, sum_b, a, b), chance in live.items():
            for a2, b2, step in ((a + 1, b, p), (a, b + 1, 1 - p)):
                state = (won_a, won_b, sum_a, sum_b, a2, b2)
                if over(rules, a2, b2):
                    rules.validate_game(a2, b2)
                    state = (won_a + (a2 > b2), won_b + (b2 > a2), sum_a + a2, sum_b + b2, 0, 0)
                if need in state[:2]:
                    share += chance * step * state[2] / (state[2] + state[3])
                else:
                    after[state] += chance * step
        live = after
    return share


@pytest.mark.parametrize("p", [0.3, 0.5, 0.62])
@pytest.mark.parametrize("best_of", [1, 3])
@pytest.mark.parametrize("rules", RULES)
def test_the_share_is_that_of_every_match_played_out(
    rules: GameFormat, best_of: int, p: float
) -> None:
    found = expected_match_share(p, match_with(rules, best_of))
    assert found == pytest.approx(played_out(p, rules, best_of), abs=1e-11)


def test_a_game_to_one_by_one_point_by_hand() -> None:
    # One point decides it, 1-0 or 0-1.
    assert expected_match_share(0.6, match_with(GameFormat(points_to=1, win_by=1))) == 0.6


def test_a_large_cap_changes_nothing_and_costs_nothing() -> None:
    started = time.perf_counter()
    large = expected_match_share(0.55, match_with(GameFormat(cap=99999), 3))
    assert time.perf_counter() - started < 1
    assert large == expected_match_share(0.55, match_with(GameFormat(), 3))


def test_a_margin_that_no_export_has_is_refused() -> None:
    with pytest.raises(ValueError, match="win by 1 or 2"):
        expected_match_share(0.5, match_with(GameFormat(win_by=3)))
