# SPDX-License-Identifier: AGPL-3.0-or-later
"""The weeks that the stability of ratings is taken over."""

import pytest

from conftest import engine_match, player
from open_evaluation.stability import Rated, stability_of, weekly_ratings
from score_data import CFG


@pytest.mark.parametrize(
    ("last", "replays"),
    [(0, 2), (6, 2), (7, 3), (8, 3), (13, 3), (14, 4)],
)
def test_the_replays_go_on_to_a_week_after_the_last_match(last: int, replays: int) -> None:
    # As in the first evaluation: every weekly date up to the last match date plus 7 days.
    ledger = [engine_match(1, day=0), engine_match(2, day=last)]
    weeks = weekly_ratings(ledger, CFG)
    assert len(weeks) == replays
    assert weeks[-1][player(1)].played == 2


def week(ratings: list[float]) -> dict[str, Rated]:
    return {player(number): Rated(rating, 10) for number, rating in enumerate(ratings)}


def test_a_week_where_every_rating_is_equal_has_no_correlation() -> None:
    level = week([3.5] * 20)
    apart = week([3 + number / 10 for number in range(20)])
    # 20 pairs of weeks can be compared. In the other two all ratings of one week are equal.
    found = stability_of([level, *[apart] * 21, level]).rank_correlation
    assert found is not None
    assert (found.members, found.median) == (20, pytest.approx(1))
    assert stability_of([level] * 30).rank_correlation is None
