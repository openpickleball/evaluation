# SPDX-License-Identifier: AGPL-3.0-or-later
import random
from dataclasses import replace

import pytest
from open_engine import Config, Match, MatchResult, RejectionReason

from open_evaluation.simulations.league import Slot, play, play_league
from open_evaluation.simulations.rating import (
    DEFAULTS,
    PUBLISHED,
    V1,
    LiveEngine,
    Variant,
    from_truth_units,
    readings_by_night,
    relative_errors,
    to_truth_scale,
    to_truth_units,
)

SKILL = {"a": 4.0, "b": 4.0, "c": 3.0, "d": 3.0}
WIN = Slot(("a", "b"), ("c", "d"), 0, games=((11, 0),))
SWAPPED = Slot(("a", "c"), ("b", "d"), 0, games=((11, 0),))


def matches(*nights: list[Slot]) -> list[Match]:
    rng = random.Random(0)
    return [match for i, night in enumerate(nights) for match in play(rng, night, {}, night=i)]


class Deaf(LiveEngine):
    """An engine that rates only the matches of player a and player b together."""

    def record(self, match: Match) -> MatchResult:
        if set(match.team_a) != {"a", "b"}:
            return MatchResult(counted=False, rating_format=match.rating_format)
        return super().record(match)


def test_the_published_variants_are_v1_and_the_defaults() -> None:
    assert [variant.name for variant in PUBLISHED] == ["v1", "Config()"]
    assert (V1.cfg, DEFAULTS.cfg) == (Config.published("v1"), Config())
    # The parameters of the first evaluation's v1, whatever the engine release.
    assert V1.cfg.parameter_fingerprint() == "f9149f3c38a01efc"


def test_differences_are_converted_by_the_side_out_scale() -> None:
    # v1 has a side-out scale of 1, and the truth has 2.9.
    assert to_truth_units(0.1, V1.cfg) == pytest.approx(0.29)
    assert from_truth_units(0.29, V1.cfg) == pytest.approx(0.1)
    assert to_truth_units(0.1, DEFAULTS.cfg) == 0.1


def test_a_rating_is_converted_as_its_distance_from_the_default() -> None:
    assert to_truth_scale(3.5, V1.cfg) == 3.5
    assert to_truth_scale(3.6, V1.cfg) == pytest.approx(3.79)
    assert to_truth_scale(3.4, V1.cfg) == pytest.approx(3.21)
    assert to_truth_scale(3.7123, DEFAULTS.cfg) == 3.7123


def test_an_error_is_relative_to_the_pool() -> None:
    ratings = {"a": 4.0, "b": 3.0, "c": 9.0}
    skill = {"a": 5.0, "b": 4.5, "c": 1.0}
    # 0.5 above the mean of a and b, against 0.25 above it in true skill.
    errors = relative_errors(ratings, skill, ["a", "b"])
    assert errors == {"a": pytest.approx(0.25), "b": pytest.approx(-0.25)}


@pytest.mark.parametrize("variant", PUBLISHED, ids=lambda variant: variant.name)
def test_an_engine_rates_live(variant: Variant) -> None:
    live = variant.start()
    (match,) = matches([WIN])
    assert (live.rating("a"), live.played("a"), live.state("a")) == (3.5, 0, None)
    assert (live.reliability("a", match.played_on), live.variety_count("a", match.played_on)) == (
        0,
        0,
    )
    assert not live.established("a", match.played_on)
    result = live.record(match)
    assert result.counted
    assert live.rating("a") == pytest.approx(3.5 + result.deltas["a"], abs=1e-5)
    assert live.truth_rating("a") == to_truth_scale(live.rating("a"), variant.cfg)
    assert live.played("a") == 1
    assert 0 < live.reliability("a", match.played_on) < 100


def test_variety_counts_partners_and_opponents_inside_the_window() -> None:
    live = DEFAULTS.start()
    # The second night is 53 weeks after the first, so only its players count then.
    first, *_, last = matches([WIN], *[[]] * 52, [SWAPPED])
    live.record(first)
    # Player a had one partner and two opponents.
    assert live.variety_count("a", first.played_on) == 3
    live.record(last)
    assert live.variety_count("a", last.played_on) == 3
    assert live.variety_count("a", first.played_on) == 5


def test_a_rejected_match_leaves_the_ratings() -> None:
    strict = Variant("strict", replace(Config(), max_doubles_partner_gap=0.01))
    live = strict.start()
    first, second = matches([WIN], [SWAPPED])
    live.record(first)
    assert live.record(second).reason is RejectionReason.DOUBLES_PARTNER_GAP
    assert live.played("a") == 1


def test_a_changed_engine_rates_its_own_way() -> None:
    league = play_league(random.Random(0), [[SWAPPED], [WIN]], SKILL)
    first, second = readings_by_night(league, Variant("deaf", Config(), Deaf))
    assert {reading.matches for reading in first} == {0}
    assert {reading.matches for reading in second} == {1}


@pytest.mark.parametrize("variant", PUBLISHED, ids=lambda variant: variant.name)
def test_the_readings_of_a_night_by_hand(variant: Variant) -> None:
    league = play_league(random.Random(0), [[WIN], [WIN]], SKILL)
    live = variant.start()
    nights = list(readings_by_night(league, variant))
    assert len(nights) == 2
    for night, readings in zip(league.nights, nights, strict=True):
        live.record(night[0])
        # The winners rise by as much as the losers fall, so half the gap is the lead.
        lead = live.truth_rating("a") - live.truth_rating("c")
        assert [reading.player for reading in readings] == [*"abcd"]
        for reading in readings:
            sign = 1 if reading.player in "ab" else -1
            assert reading.rating == live.truth_rating(reading.player)
            assert reading.true_skill == SKILL[reading.player]
            assert reading.error == pytest.approx(sign * (lead - 1) / 2)
            assert reading.reliability == live.reliability(reading.player, night[0].played_on)
            assert reading.matches == live.played(reading.player)


def test_the_readings_cover_only_the_active_players() -> None:
    league = play_league(random.Random(0), [[WIN], [WIN]], SKILL)
    left = replace(league, active=(("a", "b", "c", "d"), ("a", "b")))
    first, second = readings_by_night(left, DEFAULTS)
    assert [reading.player for reading in second] == ["a", "b"]
    # Both are rated and skilled alike, so neither has an error in a pool of two.
    assert [reading.error for reading in second] == [0, 0]
    assert first[0].error != 0
