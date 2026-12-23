# SPDX-License-Identifier: AGPL-3.0-or-later
from collections.abc import Callable
from dataclasses import replace

import pytest
from open_engine import Config, Match, MatchResult, ScoringType
from small import SMALL_BEHAVIOR, leaves, players

from open_evaluation.simulations.behavior import (
    BehaviorSizes,
    convergence_league,
    drift_direction,
    drift_league,
    isolation_leagues,
    matches_to_bar,
    recovery_league,
    run_convergence,
    run_drift,
    run_isolation,
    run_recovery,
    slope_per_year,
)
from open_evaluation.simulations.rating import DEFAULTS, LiveEngine, Variant, readings_by_night


def rescaled() -> Variant:
    """Config() on a side-out scale of 1: the same engine in units 2.9 times larger."""
    cfg = Config()
    scales = {**cfg.scale_by_scoring, ScoringType.SIDE_OUT: 1.0}
    return Variant(
        "rescaled",
        replace(cfg, scale_by_scoring=scales, k_min=cfg.k_min / 2.9, k_max=cfg.k_max / 2.9),
    )


def crosses(match: Match) -> bool:
    return len({player[0] for player in players(match)}) == 2


class NoBridges(LiveEngine):
    """An engine that never counts a match between the two pools."""

    def record(self, match: Match) -> MatchResult:
        if crosses(match):
            return MatchResult(counted=False, rating_format=match.rating_format)
        return super().record(match)


def times_played(night: tuple[Match, ...]) -> dict[str, int]:
    seen: dict[str, int] = {}
    for match in night:
        for player in players(match):
            seen[player] = seen.get(player, 0) + 1
    return seen


def test_the_default_sizes_are_the_published_ones() -> None:
    assert BehaviorSizes() == BehaviorSizes(
        pool_sizes=(16, 32, 64),
        recovery_nights=15,
        established_nights=20,
        newcomer_nights=25,
        settle_window=20,
        drift_nights=104,
        isolation_nights=30,
        cross_rates=(0, 1, 2, 4, 8),
    )


@pytest.mark.parametrize(
    "wrong", [{"pool_sizes": (16, 18)}, {"newcomer_nights": 5, "settle_window": 20}]
)
def test_sizes_that_cannot_be_played_are_refused(wrong: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        BehaviorSizes(**wrong)


def test_everyone_plays_every_round_of_a_recovery_league() -> None:
    league = recovery_league(0, 0, SMALL_BEHAVIOR, players=16)
    assert len(league.skill) == 16
    assert [times_played(night) for night in league.nights] == [
        dict.fromkeys(times_played(night), 4) for night in league.nights
    ]
    assert all(times_played(night).keys() == league.skill.keys() for night in league.nights)


def test_the_first_night_at_the_bar_counts() -> None:
    curve = [(4, 0.5), (8, 0.8), (12, 0.7), (16, 0.95)]
    assert matches_to_bar(curve, 0.8) == 8
    assert matches_to_bar(curve, 0.9) == 16
    assert matches_to_bar(curve, 0.96) is None


def test_three_newcomers_join_the_established_pool() -> None:
    league, newcomers = convergence_league(0, 0, SMALL_BEHAVIOR)
    assert {level: league.skill[player] for level, player in newcomers.items()} == {
        "low": 3.0,
        "middle": 3.8,
        "high": 4.6,
    }
    before, after = league.nights[:3], league.nights[3:]
    assert len(after) == 6
    for night, active in zip(before, league.active, strict=False):
        assert len(night) == 4 * 8
        assert len(active) == 33
        assert not set(newcomers.values()) & set(active)
    for night, active in zip(after, league.active[3:], strict=True):
        assert set(active) == set(league.skill)
        assert times_played(night) == dict.fromkeys(active, 4)


def test_the_pool_of_a_drift_league_keeps_its_size() -> None:
    league = drift_league(0, 0, SMALL_BEHAVIOR)
    assert len(league.nights) == 14
    gone: set[str] = set()
    for number, (night, active) in enumerate(zip(league.nights, league.active, strict=True)):
        assert times_played(night) == dict.fromkeys(active, 3)
        assert len(active) == 40
        assert not gone & set(active)
        if number:
            gone |= set(league.active[number - 1]) - set(active)
    assert gone
    assert len(league.skill) >= 40 + len(gone)


def test_the_gap_trend_is_per_year() -> None:
    assert slope_per_year([0.5, 0.6, 0.7]) == pytest.approx(5.2)


def test_a_small_trend_has_no_direction() -> None:
    assert [drift_direction(slope) for slope in (0.02, 0.01, 0, -0.01, -0.02)] == [
        "inflation",
        "no clear drift",
        "no clear drift",
        "no clear drift",
        "deflation",
    ]


def test_the_pools_meet_only_as_often_as_the_rate_says() -> None:
    leagues = isolation_leagues(0, 0, SMALL_BEHAVIOR)
    assert leagues.by_rate.keys() == {0, 1, 4}
    for rate, league in leagues.by_rate.items():
        assert [sum(map(crosses, night)) for night in league.nights] == [0] * 4 + [rate] * 4
        for match in filter(crosses, league.nights[-1]):
            assert {player[0] for player in match.team_a} == {"A"}
            assert {player[0] for player in match.team_b} == {"B"}
        for night in league.nights:
            assert max(times_played(night).values()) <= 3


def test_every_rate_replays_the_same_first_phase() -> None:
    small = isolation_leagues(0, 0, SMALL_BEHAVIOR).by_rate
    alone = isolation_leagues(0, 0, replace(SMALL_BEHAVIOR, cross_rates=(4,))).by_rate
    assert small[0].nights[:4] == small[4].nights[:4]
    assert alone[4] == small[4]


def test_pools_that_never_meet_keep_equal_means() -> None:
    # Every match only moves points around in one pool, so both means stay at the start.
    result = run_isolation(0, 2, SMALL_BEHAVIOR)
    assert result.offset_phase1.median == pytest.approx(-result.true_offset.median)
    apart = result.rates[0]
    assert apart.offset_end.median == pytest.approx(-result.true_offset.median)
    assert (apart.nights_to_within, apart.cross_matches_to_within, apart.never) == (None, None, 2)


def test_an_engine_that_ignores_bridge_matches_never_closes_the_gap() -> None:
    changed = run_isolation(0, 2, SMALL_BEHAVIOR, Variant("no bridges", Config(), NoBridges))
    usual = run_isolation(0, 2, SMALL_BEHAVIOR)
    assert (changed.rates[2].cross, usual.rates[2].cross) == (4, 4)
    # The means move a little, because the players who met the other pool are less certain,
    # and a match between unequally certain players does not move all of them equally.
    still = pytest.approx(-changed.true_offset.median, abs=0.005)
    assert changed.rates[2].offset_end.median == still
    assert usual.rates[2].offset_end.median != still
    assert usual.rates[2].offset_end.median > changed.rates[2].offset_end.median


@pytest.mark.parametrize("run", [run_convergence, run_drift, run_isolation, run_recovery])
def test_results_do_not_depend_on_the_unit_of_the_ratings(run: Callable[..., object]) -> None:
    def numbers(result: object) -> list[float]:
        return [value for _, value in leaves(result, "") if isinstance(value, float)]

    found = numbers(run(0, 1, SMALL_BEHAVIOR, rescaled()))
    assert found == pytest.approx(numbers(run(0, 1, SMALL_BEHAVIOR, DEFAULTS)), abs=1e-9)


def test_the_readings_of_a_drift_league_follow_its_pool() -> None:
    league = drift_league(0, 0, SMALL_BEHAVIOR)
    for night, active in zip(readings_by_night(league, DEFAULTS), league.active, strict=True):
        assert tuple(reading.player for reading in night) == active
        assert all(reading.matches >= 3 for reading in night)
        assert sum(reading.error for reading in night) == pytest.approx(0, abs=1e-9)


def test_the_seed_changes_the_numbers() -> None:
    assert run_drift(0, 1, SMALL_BEHAVIOR) != run_drift(1, 1, SMALL_BEHAVIOR)
