# SPDX-License-Identifier: AGPL-3.0-or-later
import random
from collections import Counter
from collections.abc import Callable
from dataclasses import replace

import pytest
from open_engine import Config, Match, MatchType, RatingFormat, ScoringType
from small import SMALL_GAMING, leaves, players

from open_evaluation.simulations.gaming import (
    GamingSizes,
    carrying_leagues,
    carrying_schedule,
    closed_groups,
    collusion_leagues,
    collusion_slots,
    farming_leagues,
    farming_schedule,
    gap_bin,
    lopsided_analytic,
    lopsided_residual,
    run_carrying,
    run_farming,
    run_lopsided,
    run_padding,
    run_sandbagging,
    sandbag_leagues,
)
from open_evaluation.simulations.league import START, League, names, play
from open_evaluation.simulations.rating import DEFAULTS, PUBLISHED, Variant, readings_by_night

BACKGROUND = names("B", 22)
MATCH = {"played_on": START, "rating_format": RatingFormat.DOUBLES, "match_type": MatchType.LEAGUE}


def changed(name: str, **fields: object) -> Variant:
    return Variant(name, replace(Config(), **fields))


def of_player(night: tuple[Match, ...], player: str) -> list[Match]:
    return [match for match in night if player in players(match)]


def points(match: Match, player: str) -> tuple[int, int]:
    """The points of the player's team and of the other team."""
    a, b = match.games[0]
    return (a, b) if player in match.team_a else (b, a)


def last_error(league: League, variant: Variant, player: str) -> float:
    *_, last = readings_by_night(league, variant)
    return next(reading.error for reading in last if reading.player == player)


def test_the_default_sizes_are_the_published_ones() -> None:
    assert GamingSizes() == GamingSizes(
        carry_background=22,
        carry_nights=30,
        carry_fractions=(0.0, 0.5, 1.0),
        lopsided_players=32,
        lopsided_nights=30,
        lopsided_burn_in=10,
        sandbag_background=23,
        sandbag_established=20,
        sandbag_tank=5,
        sandbag_after=20,
        farm_background=32,
        farm_weak=11,
        farm_established=20,
        farm_nights=20,
        collusion_background=24,
        collusion_established=20,
        collusion_sizes=(10, 20, 40),
        closed_league=24,
        closed_established=20,
        closed_nights=20,
        closed_sizes=(4, 8),
    )


@pytest.mark.parametrize("fractions", [(0.5, 1.0), (0.0, 0.5)])
def test_carrying_needs_its_two_ends(fractions: tuple[float, ...]) -> None:
    with pytest.raises(ValueError):
        GamingSizes(carry_fractions=fractions)


def test_a_carried_pair_always_plays_together() -> None:
    schedule = carrying_schedule(random.Random(1), BACKGROUND, ("W", "S"), 1.0, nights=4)
    for night in schedule:
        assert Counter(player for slot in night for player in slot.players) == dict.fromkeys(
            [*BACKGROUND, "W", "S"], 3
        )
        assert sum(slot.team_a == ("W", "S") for slot in night) == 3


def test_a_pair_carried_half_the_time_is_mixed_in_the_other_rounds() -> None:
    schedule = carrying_schedule(random.Random(1), BACKGROUND, ("W", "S"), 0.5, nights=30)
    carried = sum(slot.team_a == ("W", "S") for night in schedule for slot in night)
    assert 30 < carried < 60


def test_a_carried_pair_has_one_rating() -> None:
    result = run_carrying(0, 1, SMALL_GAMING)
    for row in result.rows:
        if row.fraction == 1:
            # The same rating for two players whose true skills are 1.6 apart.
            assert row.w_error.median - row.s_error.median == pytest.approx(1.6)
        if row.fraction == 0:
            assert row.w_effect.median == row.s_effect.median == 0


def test_the_partner_gap_filter_rejects_matches() -> None:
    result = run_carrying(0, 1, replace(SMALL_GAMING, carry_nights=20))
    assert [row.config for row in result.filtered] == ["v1", "Config()"]
    assert all(0 < row.rejected.median < 1 for row in result.filtered)
    (carried,) = (
        row for row in result.rows if (row.config, row.model, row.fraction) == ("v1", "mean", 1)
    )
    assert result.filtered[0].w_error_without == carried.w_error


@pytest.mark.parametrize("lopsided_first", [True, False])
def test_the_residual_is_taken_from_the_side_of_the_lopsided_team(lopsided_first: bool) -> None:
    skill = {"a": 4.5, "b": 2.5, "c": 3.6, "d": 3.4}
    teams = (("a", "b"), ("c", "d")) if lopsided_first else (("c", "d"), ("a", "b"))
    score = (5, 11) if lopsided_first else (11, 5)
    match = Match(match_id="m", team_a=teams[0], team_b=teams[1], games=(score,), **MATCH)
    # The engine gave team A 0.6 or 0.4, so the lopsided team 0.6 both times.
    gap, residual = lopsided_residual(match, skill, 0.6 if lopsided_first else 0.4)
    assert gap == pytest.approx(1.8)
    assert residual == pytest.approx(5 / 16 - 0.6)


def test_a_gap_on_an_edge_goes_in_the_higher_bin() -> None:
    assert [gap_bin(gap) for gap in (0, 0.49, 0.5, 0.99, 1.0, 3)] == [0, 0, 1, 1, 2, 2]


def test_the_analytic_check_by_hand() -> None:
    mean, weaker = lopsided_analytic()
    assert (mean.true_share, mean.engine_share, weaker.engine_share) == (0.5, 0.5, 0.5)
    assert weaker.true_share == pytest.approx(1 / (1 + 10 ** ((3.5 - 19 / 6) / 2.9)))


def test_every_match_after_the_burn_in_has_a_residual() -> None:
    result = run_lopsided(0, 2, SMALL_GAMING)
    counts = Counter[tuple[str, str]]()
    for row in result.rows:
        if not row.filtered:
            counts[row.config, row.model] += row.matches
    # 2 replicates of 3 nights with 3 rounds on 8 courts.
    assert set(counts.values()) == {2 * 3 * 3 * 8}


def test_only_the_tank_nights_are_tanked() -> None:
    leagues = sandbag_leagues(0, 0, SMALL_GAMING)
    hard, soft = leagues["hard"], leagues["soft"]
    # 3 nights before the tank and 2 in it.
    assert hard.nights[:3] == soft.nights[:3]
    for number, night in enumerate(hard.nights):
        played = of_player(night, "X")
        assert len(played) == 3
        assert ({points(match, "X") for match in played} == {(0, 11)}) == (number in (3, 4))
    assert hard.skill["X"] == soft.skill["X"] == 4.2


def test_a_soft_tank_wins_fewer_points() -> None:
    sizes = replace(SMALL_GAMING, sandbag_established=20, sandbag_tank=20, sandbag_after=1)
    league = sandbag_leagues(0, 0, sizes)["soft"]

    def share(nights: tuple[tuple[Match, ...], ...]) -> float:
        scores = [points(match, "X") for night in nights for match in of_player(night, "X")]
        return sum(own for own, _ in scores) / sum(own + other for own, other in scores)

    assert share(league.nights[20:40]) < share(league.nights[:20]) - 0.05


def test_the_farmer_meets_only_weak_players() -> None:
    background = names("B", 32)
    weak = background[:11]
    farmed = farming_schedule(
        random.Random(1), background, "F", weak, established=2, farming=3, control=False
    )
    for number, night in enumerate(farmed):
        for first in range(0, 24, 8):
            round_ = night[first : first + 8]
            seated = [player for slot in round_ for player in slot.players]
            assert len(seated) == len(set(seated)) == 32
            assert "F" in seated
            if number >= 2:
                assert set(round_[0].players) - {"F"} < set(weak)
    control = farming_schedule(
        random.Random(1), background, "F", weak, established=2, farming=3, control=True
    )
    assert control[:2] == farmed[:2]
    assert any(set(slot.players) - {"F"} - set(weak) for slot in control[2] if "F" in slot.players)


def test_the_weak_group_has_the_lowest_true_skill() -> None:
    league = farming_leagues(0, 0, SMALL_GAMING)["farming", "mean"]
    met = {
        player
        for night in league.nights[3:]
        for match in of_player(night, "F")
        for player in players(match)
    } - {"F"}
    lowest = sorted(set(league.skill) - {"F"}, key=lambda player: league.skill[player])[:11]
    assert met <= set(lowest)


def test_the_target_wins_every_fabricated_match_with_each_partner_in_turn() -> None:
    fabricated = collusion_slots(["T", "x", "y", "z"], 4, MatchType.SELF_REPORTED)
    assert [slot.team_a for slot in fabricated] == [("T", "x"), ("T", "y"), ("T", "z"), ("T", "x")]
    assert {slot.games for slot in fabricated} == {((11, 0),)}
    for slot in fabricated:
        assert set(slot.players) == {"T", "x", "y", "z"}
        assert len(slot.confirmed_by & set(slot.team_a)) == 1
        assert len(slot.confirmed_by & set(slot.team_b)) == 1
    league = collusion_slots(["T", "x", "y", "z"], 1, MatchType.LEAGUE)
    assert league[0].confirmed_by == frozenset()


@pytest.mark.parametrize("variant", PUBLISHED, ids=lambda variant: variant.name)
def test_fabricated_matches_only_move_points_inside_the_group(variant: Variant) -> None:
    group = ["T", "x", "y", "z"]
    live = variant.start()
    for match in play(random.Random(0), collusion_slots(group, 9, MatchType.LEAGUE), {}, night=0):
        assert live.record(match).counted
    assert sum(live.rating(player) for player in group) == pytest.approx(4 * 3.5)
    assert live.rating("T") > 3.5


def test_one_fabricated_match_a_round_among_honest_ones() -> None:
    leagues, group = collusion_leagues(0, 0, SMALL_GAMING)
    league = leagues[MatchType.SELF_REPORTED, 8]
    fabricated = [
        [match for match in night if set(players(match)) == set(group)] for night in league.nights
    ]
    # 8 matches at 3 rounds a night, after 3 established nights.
    assert [len(night) for night in fabricated[3:]] == [3, 3, 2]
    assert {match.match_type for night in fabricated[3:] for match in night} == {
        MatchType.SELF_REPORTED
    }
    assert [len(night) for night in league.nights] == [18, 18, 18, 18, 18, 12]
    for night in league.nights:
        assert len({match.sequence for match in night}) == len(night)


def test_a_closed_group_joins_late_and_plays_only_itself() -> None:
    for size, (league, group) in closed_groups(0, 0, SMALL_GAMING).items():
        assert len(group) == size
        assert [len(active) for active in league.active] == [24] * 3 + [24 + size] * 3
        for night in league.nights[3:]:
            for match in night:
                assert len(set(players(match)) & set(group)) in (0, 4)
        assert {league.skill[player] for player in group} == {3.0}
    # In a group of 4, three rounds make every pair partners once.
    league, group = closed_groups(0, 0, SMALL_GAMING)[4]
    pairs = [
        frozenset(team)
        for match in of_player(league.nights[3], group[0])
        for team in (match.team_a, match.team_b)
    ]
    assert len(set(pairs)) == 6


def test_a_closed_group_shows_no_offset_whatever_its_level() -> None:
    result = run_padding(0, 1, SMALL_GAMING)
    for row in result.closed:
        assert row.offset_error.median == pytest.approx(-row.true_offset.median)
    assert [row.variety_count.median for row in result.closed if row.size == 4] == [6, 6]
    assert [row.variety_factor.median for row in result.closed if row.size == 4] == [0.5, 0.5]


def test_the_win_weight_changes_the_sandbagging_drop() -> None:
    result = run_sandbagging(0, 1, SMALL_GAMING, (DEFAULTS, changed("wins", win_weight=0.5)))
    drops = {(row.config, row.mode): row.drop.median for row in result.rows}
    assert drops["wins", "hard"] != pytest.approx(drops["Config()", "hard"], abs=0.001)


def test_the_repeat_limit_decides_how_many_fabricated_matches_count() -> None:
    sizes = replace(SMALL_GAMING, collusion_sizes=(18,))
    unlimited = changed("unlimited", self_reported_max_repeats=1000)
    result = run_padding(0, 1, sizes, (DEFAULTS, unlimited))
    shares = {(row.config, row.match_type): row.counted_share for row in result.collusion}
    # Three matchups with at most 4 counted matches each.
    assert shares["Config()", "self_reported"] == pytest.approx(12 / 18)
    assert shares["unlimited", "self_reported"] == 1
    assert shares["Config()", "league"] == 1


def test_the_self_reported_weight_changes_what_the_target_gains() -> None:
    weights = {**Config().match_weights, MatchType.SELF_REPORTED: 0.0625}
    result = run_padding(0, 1, SMALL_GAMING, (DEFAULTS, changed("light", match_weights=weights)))
    gains = {
        (row.config, row.match_type, row.fabricated): row.target_gain.median
        for row in result.collusion
    }
    assert 0 < gains["light", "self_reported", 8] < gains["Config()", "self_reported", 8]
    assert gains["light", "league", 8] == gains["Config()", "league", 8]


def test_variants_with_one_name_stay_apart() -> None:
    twice = (changed("same"), changed("same", win_weight=0.5))
    first, _, second, _ = run_sandbagging(0, 1, SMALL_GAMING, twice).rows
    assert first.config == second.config
    assert first.drop != second.drop


@pytest.mark.parametrize(
    "run", [run_carrying, run_lopsided, run_sandbagging, run_farming, run_padding]
)
def test_results_do_not_depend_on_the_unit_of_the_ratings(run: Callable[..., object]) -> None:
    cfg = Config()
    larger = changed(
        "Config()",
        scale_by_scoring={**cfg.scale_by_scoring, ScoringType.SIDE_OUT: 1.0},
        k_min=cfg.k_min / 2.9,
        k_max=cfg.k_max / 2.9,
    )

    def numbers(variant: Variant) -> list[float]:
        result = run(0, 1, SMALL_GAMING, (variant,))
        return [value for _, value in leaves(result, "") if isinstance(value, float)]

    assert numbers(larger) == pytest.approx(numbers(DEFAULTS), abs=1e-9)


def test_the_readings_show_the_sandbagger_fall() -> None:
    league = sandbag_leagues(0, 0, SMALL_GAMING)["hard"]
    errors = [
        next(reading.error for reading in night if reading.player == "X")
        for night in readings_by_night(league, DEFAULTS)
    ]
    assert errors[4] < errors[2] - 0.2
    result = run_sandbagging(0, 1, SMALL_GAMING, (DEFAULTS,))
    assert result.rows[1].before.median == pytest.approx(errors[2])
    assert result.rows[1].end.median == pytest.approx(errors[-1])


def test_the_readings_of_a_closed_group_start_when_it_joins() -> None:
    league, group = closed_groups(0, 0, SMALL_GAMING)[4]
    nights = list(readings_by_night(league, DEFAULTS))
    members = [[r for r in night if r.player in group] for night in nights]
    assert [len(night) for night in members] == [0, 0, 0, 4, 4, 4]
    assert [{r.matches for r in night} for night in members[3:]] == [{3}, {6}, {9}]
    assert all(r.reliability > 0 and r.error > 0 for r in members[-1])


def test_the_carried_player_is_rated_too_high() -> None:
    leagues = carrying_leagues(0, 0, SMALL_GAMING)
    carried = next(arm for arm in leagues if (arm.fraction, arm.model) == (1.0, "mean"))
    assert last_error(leagues[carried], DEFAULTS, "W") > 0.5
