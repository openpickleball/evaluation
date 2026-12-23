# SPDX-License-Identifier: AGPL-3.0-or-later
import random
from datetime import date

import pytest
from open_engine import MatchType, expected_point_share

from open_evaluation.simulations.league import (
    League,
    Slot,
    draw_round,
    draw_skills,
    pair_up,
    play,
    play_league,
    seeded,
    shuffled_night,
    slots,
    team_skill,
)

SKILL = {"a": 4.5, "b": 2.5, "c": 3.5, "d": 3.5}
EVEN = Slot(("a", "b"), ("c", "d"), 0)
PLAYERS = [f"p{number}" for number in range(10)]


def test_the_generator_depends_on_the_seed_the_scenario_and_the_replicate() -> None:
    draws = {seeded(*key).random() for key in ((0, "x", 0), (1, "x", 0), (0, "y", 0), (0, "x", 1))}
    assert len(draws) == 4
    assert seeded(0, "x", 0).random() == random.Random("0-x-0").random()


def test_true_skills_are_clipped() -> None:
    skill = draw_skills(random.Random(1), PLAYERS, mean=4.0, sd=50)
    assert list(skill) == PLAYERS
    assert set(skill.values()) == {2.5, 5.5}


def test_a_team_is_the_mean_or_counts_the_weaker_player_twice() -> None:
    assert team_skill(4.5, 2.5, "mean") == 3.5
    assert team_skill(4.5, 2.5, "weaker-weighted") == pytest.approx(19 / 6)
    assert team_skill(2.5, 4.5, "weaker-weighted") == team_skill(4.5, 2.5, "weaker-weighted")
    with pytest.raises(ValueError):
        team_skill(4.5, 2.5, "median")


def test_a_round_seats_every_player_once() -> None:
    drawn = draw_round(random.Random(1), PLAYERS[:8], courts=2)
    assert sorted(player for a, b in drawn for player in a + b) == PLAYERS[:8]


def test_a_player_who_must_play_never_sits_out() -> None:
    rng = random.Random(1)
    for _ in range(30):
        drawn = draw_round(rng, PLAYERS, courts=1, must_play=frozenset({"p3"}))
        four = [player for a, b in drawn for player in a + b]
        assert len(set(four)) == 4
        assert "p3" in four


def test_a_round_needs_enough_players() -> None:
    with pytest.raises(ValueError):
        draw_round(random.Random(1), PLAYERS, courts=3)


def test_pairs_and_slots_keep_the_order() -> None:
    pairings = pair_up([*"abcdefgh"])
    assert pairings == [(("a", "b"), ("c", "d")), (("e", "f"), ("g", "h"))]
    assert [(slot.team_a, slot.sequence) for slot in slots(pairings, 6)] == [
        (("a", "b"), 6),
        (("e", "f"), 7),
    ]


def test_a_night_numbers_its_matches_through_the_rounds() -> None:
    night = shuffled_night(random.Random(1), PLAYERS, rounds=3)
    assert [slot.sequence for slot in night] == [0, 1, 2, 3, 4, 5]


def test_a_game_goes_to_11_and_is_won_by_2() -> None:
    rng = random.Random(1)
    games = [play(rng, [EVEN], SKILL, night=0)[0].games[0] for _ in range(300)]
    for won, lost in (sorted(game, reverse=True) for game in games):
        assert (won == 11 and lost <= 9) or (won > 11 and won - lost == 2)
    assert max(max(game) for game in games) > 11


@pytest.mark.parametrize("model", ["mean", "weaker-weighted"])
def test_each_rally_is_won_with_the_engines_share(model: str) -> None:
    rng = random.Random(1)
    games = [play(rng, [EVEN], SKILL, night=0, model=model)[0].games[0] for _ in range(4000)]
    share = expected_point_share(team_skill(4.5, 2.5, model), 3.5, 2.9)
    # A game stops when one side is ahead, which pulls its share from an even one a little.
    won = sum(a for a, _ in games) / sum(a + b for a, b in games)
    assert won == pytest.approx(share, abs=0.01)


def test_a_fixed_score_draws_nothing() -> None:
    rng = random.Random(1)
    state = rng.getstate()
    slot = Slot(
        ("a", "b"),
        ("c", "d"),
        4,
        match_type=MatchType.SELF_REPORTED,
        games=((11, 0),),
        confirmed_by=frozenset({"a", "c"}),
    )
    (match,) = play(rng, [slot], {}, night=2)
    assert rng.getstate() == state
    assert (match.match_id, match.sequence) == ("n002-s004", 4)
    assert match.played_on == date(2025, 1, 20)
    assert match.games == ((11, 0),)
    assert (match.match_type, match.confirmed_by) == (slot.match_type, slot.confirmed_by)


def test_a_league_is_played_night_by_night() -> None:
    schedule = [[EVEN], [EVEN, Slot(("a", "c"), ("b", "d"), 1)]]
    league = play_league(random.Random(1), schedule, SKILL)
    assert [len(night) for night in league.nights] == [1, 2]
    assert league.active == (tuple(SKILL), tuple(SKILL))
    assert league.skill == SKILL
    assert league.last_day == date(2025, 1, 13)


def test_every_night_of_a_league_needs_its_active_players() -> None:
    with pytest.raises(ValueError):
        League(nights=((), ()), skill=SKILL, active=(tuple(SKILL),))
