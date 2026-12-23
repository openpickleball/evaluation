# SPDX-License-Identifier: AGPL-3.0-or-later
from collections.abc import Sequence
from dataclasses import fields, replace
from datetime import timedelta

import pytest
from open_engine import RatingFormat, replay

from conftest import DAY, engine_match, player
from open_evaluation.quartiles import Quartiles
from open_evaluation.stability import (
    Checkpoint,
    Rated,
    Stability,
    settling_of,
    stability_of,
    trajectories,
    weekly_ratings,
)
from score_data import CFG, small_ledger


def path(*parts: tuple[float, int]) -> list[float]:
    """Ratings after each match, given as a rating and the number of matches it lasts."""
    return [rating for rating, matches in parts for _ in range(matches)]


def players_with(paths: Sequence[list[float]]) -> dict[str, list[float]]:
    return {player(number): one for number, one in enumerate(paths, start=1)}


def test_settling_by_hand() -> None:
    # Player n is 1 away for n matches and then at the later level, 4.
    found = settling_of(players_with([path((5, n), (4, 40 - n)) for n in range(1, 21)]))
    assert found is not None
    assert (found.players, found.never_settled) == (20, 0)
    assert [one.after for one in found.checkpoints] == [1, 3, 5, 10, 15, 20, 25, 30]
    assert [one.within for one in found.checkpoints] == [0, 0.1, 0.2, 0.45, 0.7, 0.95, 1, 1]
    # After 15 matches 14 of the players are at their level and 6 are 1 away from it.
    assert found.checkpoints[4] == Checkpoint(15, Quartiles(20, 0, 0, 1), 0.7)
    # They settle at their matches 2 to 21.
    assert found.matches_to_settle == Quartiles(20, 6.75, 11.5, 16.25)


def test_the_later_level_is_the_mean_after_the_last_ten_matches() -> None:
    found = settling_of(players_with([path((3, 30), (4, 5), (5, 5))] * 20))
    assert found is not None
    assert found.checkpoints[0].distance == Quartiles(20, 1.5, 1.5, 1.5)


def test_a_rating_a_quarter_away_is_within_and_a_later_departure_counts() -> None:
    found = settling_of(players_with([path((4.25, 5), (4.5, 1), (4, 30))] * 20))
    assert found is not None
    assert [one.within for one in found.checkpoints[:3]] == [1, 1, 1]
    assert found.matches_to_settle == Quartiles(20, 7, 7, 7)
    always = settling_of(players_with([path((4.25, 20), (4, 10))] * 20))
    assert always is not None
    assert always.matches_to_settle == Quartiles(20, 1, 1, 1)


def test_a_player_who_only_gets_there_in_the_last_ten_matches_never_settled() -> None:
    never = path((5, 30), (4, 10))
    just = path((5, 29), (4, 11))
    found = settling_of(players_with([never] * 2 + [just] * 20))
    assert found is not None
    assert (found.players, found.never_settled) == (22, 2)
    assert found.matches_to_settle == Quartiles(20, 30, 30, 30)


def test_fewer_than_20_players_who_settled_have_no_quartiles() -> None:
    found = settling_of(players_with([path((5, 30), (4, 10))] * 2 + [path((4, 40))] * 19))
    assert found is not None
    assert (found.matches_to_settle, found.never_settled) == (None, 2)


def test_fewer_than_20_players_with_30_matches_give_nothing_at_all() -> None:
    enough, short = path((4, 30)), path((4, 29))
    assert settling_of(players_with([enough] * 19 + [short] * 5)) is None
    assert settling_of(players_with([enough] * 20)) is not None


def week(changes: Sequence[float], played: int, before: int = 10) -> dict[str, Rated]:
    """A week's end, where player n is at 3 + n / 10 plus their change."""
    return {
        player(number): Rated(3 + number / 10 + change, before + played)
        for number, change in enumerate(changes)
    }


def test_the_weekly_change_by_hand() -> None:
    changes = [number / 100 * (-1) ** number for number in range(20)]
    found = stability_of([week([0] * 20, 0), week(changes, 1)])
    # The signs do not matter: the changes are 0, 0.01 to 0.19.
    assert found.weekly_change is not None
    assert found.weekly_change.members == 20
    assert found.weekly_change.median == pytest.approx(0.095)
    assert found.weekly_change.q3 == pytest.approx(0.1425)
    assert found.rank_correlation is None  # one week


def test_a_player_who_did_not_play_or_is_new_has_no_weekly_change() -> None:
    first, second = week([0] * 21, 0), week([0.1] * 21, 1)
    idle = second | {player(0): Rated(3, 10)}
    found = stability_of([first, idle]).weekly_change
    assert found is not None
    assert (found.members, found.q1) == (20, pytest.approx(0.1))
    new = first | {player(0): Rated(3, 9), player(1): Rated(3.1, 9)}
    assert stability_of([new, second]).weekly_change is None


def test_the_same_few_players_over_many_weeks_are_still_few() -> None:
    weeks = [week([0.01 * number] * 19, number) for number in range(30)]
    assert stability_of(weeks) == Stability(None, None)


def test_the_rank_correlation_of_each_week_with_the_one_before() -> None:
    level = week([0] * 20, 0)
    # Players 0 and 1 change places every week: 1 - 6 * 2 / (20 * 399).
    swapped = level | {player(0): level[player(1)], player(1): level[player(0)]}
    found = stability_of([level, swapped] * 10 + [level]).rank_correlation
    assert found is not None
    assert found.members == 20
    assert found.q1 == found.q3 == pytest.approx(1 - 12 / 7980)
    # One step fewer, or one player fewer in a week, and there are not 20 weeks.
    assert stability_of([level, swapped] * 10).rank_correlation is None
    fewer = {key: one for key, one in level.items() if key != player(5)}
    assert stability_of([level, swapped] * 10 + [fewer]).rank_correlation is None


def test_no_result_of_stability_names_more_than_quartiles() -> None:
    assert [field.name for field in fields(Stability)] == ["weekly_change", "rank_correlation"]


def test_a_rating_is_followed_after_each_match_that_counts() -> None:
    ledger = small_ledger()
    found = trajectories(ledger[::-1], CFG)
    # All 13 matches have the same four players, and the engine declines match 11.
    assert {key: len(one) for key, one in found.items()} == {
        player(number): 12 for number in (1, 2, 3, 4)
    }
    after_first = replay(ledger[:1], cfg=CFG, as_of=ledger[0].played_on)
    first = after_first.players[player(1)].ratings[RatingFormat.DOUBLES].rating
    assert found[player(1)][0] == pytest.approx(first)
    assert found[player(1)][0] > 3.5 > found[player(3)][0]


def test_only_matches_that_move_overall_doubles_are_followed() -> None:
    singles = engine_match(1, day=1, a=(1,), b=(3,), rating_format=RatingFormat.SINGLES)
    mixed = engine_match(2, day=2, rating_format=RatingFormat.MIXED_DOUBLES)
    ledger = [singles, mixed, engine_match(3, day=3)]
    assert {len(one) for one in trajectories(ledger, CFG).values()} == {2}
    apart = replace(CFG, params_version=None, category_feeds_parent=False)
    assert {len(one) for one in trajectories(ledger, apart).values()} == {1}
    assert trajectories([singles], CFG) == {}


def test_the_weekly_ratings_are_replays_a_week_apart_from_the_first_match() -> None:
    ledger = [engine_match(number, day=day) for number, day in ((1, 2), (2, 9), (3, 10), (4, 20))]
    weeks = weekly_ratings(ledger[::-1], CFG)
    # Days 2, 9, 16 and 23: the last one is the first that has every match.
    assert [one[player(1)].played for one in weeks] == [1, 2, 3, 4]
    engine = replay(ledger[:3], cfg=CFG, as_of=DAY + timedelta(days=16))
    state = engine.players[player(1)].ratings[RatingFormat.DOUBLES]
    assert weeks[2][player(1)].rating == state.rating


def test_a_last_match_on_the_day_of_a_replay_adds_no_idle_week() -> None:
    ledger = [engine_match(1, day=0), engine_match(2, day=7)]
    assert len(weekly_ratings(ledger, CFG)) == 2
    assert weekly_ratings([], CFG) == []


def test_a_player_of_singles_only_has_no_weekly_rating() -> None:
    singles = engine_match(1, a=(1,), b=(3,), rating_format=RatingFormat.SINGLES)
    assert weekly_ratings([singles], CFG) == [{}]
