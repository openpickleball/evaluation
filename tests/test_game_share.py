# SPDX-License-Identifier: AGPL-3.0-or-later
import time
from collections import defaultdict
from dataclasses import replace

import pytest
from open_engine import GameFormat, Match

from conftest import engine_match
from open_evaluation.game_share import expected_match_share


def match_to(points_to: int, best_of: int = 1) -> Match:
    return replace(
        engine_match(1), game_format=GameFormat(points_to=points_to), best_of=best_of, games=()
    )


def enumerated(p: float, points_to: int, best_of: int) -> float:
    """The share by playing out every match point by point, until almost no chance is left."""
    need = best_of // 2 + 1
    share = 0.0
    # Games won by each side, points of the finished games, points of this game.
    live: dict[tuple[int, ...], float] = {(0, 0, 0, 0, 0, 0): 1.0}
    while sum(live.values()) > 1e-13:
        after: defaultdict[tuple[int, ...], float] = defaultdict(float)
        for (won_a, won_b, sum_a, sum_b, a, b), chance in live.items():
            for a2, b2, step in ((a + 1, b, p), (a, b + 1, 1 - p)):
                state = (won_a, won_b, sum_a, sum_b, a2, b2)
                if max(a2, b2) >= points_to and abs(a2 - b2) >= 2:
                    state = (won_a + (a2 > b2), won_b + (b2 > a2), sum_a + a2, sum_b + b2, 0, 0)
                if need in state[:2]:
                    share += chance * step * state[2] / (state[2] + state[3])
                else:
                    after[state] += chance * step
        live = after
    return share


def test_a_game_to_one_point_by_hand() -> None:
    # The first two points end it 2-0 or 0-2, or it is 1-1. Then it ends 3-1, 4-2, and so on.
    p, q = 0.6, 0.4
    level = 2 * p * q
    by_hand = p * p + sum(
        level**k * (p * p * (k + 2) + q * q * k) / (2 * k + 2) for k in range(1, 60)
    )
    assert expected_match_share(p, match_to(1)) == pytest.approx(by_hand, abs=1e-12)


@pytest.mark.parametrize("p", [0.3, 0.5, 0.62])
@pytest.mark.parametrize(
    ("points_to", "best_of"), [(2, 1), (4, 1), (11, 1), (2, 3), (3, 3), (2, 5)]
)
def test_the_share_is_that_of_every_match_played_out(
    p: float, points_to: int, best_of: int
) -> None:
    found = expected_match_share(p, match_to(points_to, best_of))
    assert found == pytest.approx(enumerated(p, points_to, best_of), abs=1e-11)


@pytest.mark.parametrize("best_of", [1, 3, 5])
@pytest.mark.parametrize("points_to", [11, 15, 21])
def test_the_two_teams_share_all_the_points(points_to: int, best_of: int) -> None:
    match = match_to(points_to, best_of)
    assert expected_match_share(0.5, match) == pytest.approx(0.5, abs=1e-12)
    ours, theirs = expected_match_share(0.57, match), expected_match_share(0.43, match)
    assert ours + theirs == pytest.approx(1, abs=1e-12)
    assert ours > 0.5


def test_a_certain_winner_gets_every_point() -> None:
    assert expected_match_share(1.0, match_to(11, 3)) == 1
    assert expected_match_share(0.0, match_to(11, 3)) == 0


def test_the_scores_of_the_match_are_not_read() -> None:
    other = replace(match_to(11), games=((11, 0),))
    assert expected_match_share(0.55, other) == expected_match_share(0.55, match_to(11))


@pytest.mark.parametrize("rules", [GameFormat(win_by=1), GameFormat(cap=15)])
def test_the_other_rules_of_an_export_have_a_share(rules: GameFormat) -> None:
    """The exact values are in test_game_rules_share.py."""
    match = replace(match_to(11), game_format=rules)
    assert expected_match_share(0.5, match) == pytest.approx(0.5, abs=1e-12)


def test_the_longest_common_match_is_quick() -> None:
    started = time.perf_counter()
    for step in range(10):
        expected_match_share(0.5 + step / 1000, match_to(21, 3))
    assert time.perf_counter() - started < 2
