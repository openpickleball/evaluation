# SPDX-License-Identifier: AGPL-3.0-or-later
"""The formula of every label, worked out by hand, and what the engine itself says."""

import math
from dataclasses import replace
from datetime import timedelta

import pytest
from open_engine import MatchType, RatingFormat, reliability

from open_evaluation.simulations.label_leagues import Event, LabelWorld, play_labelled
from open_evaluation.simulations.labels import (
    CANDIDATES,
    LABELS,
    PRESENT,
    Facts,
    History,
    LabelEngine,
    label_values,
)
from open_evaluation.simulations.league import Team, night_date
from open_evaluation.simulations.noisy_league import entered_match
from open_evaluation.simulations.rating import V1

CFG = V1.cfg
FACTS = Facts(
    present=80.0,
    faster=(75.0, 70.0, 50.0),
    certainty=88.0,
    matches=40,
    partner_share=0.25,
    self_reported_share=0.0,
    lean=0.0,
    flagged=False,
    connected=True,
)


def value(label: str, **changes: object) -> float:
    found = label_values(replace(FACTS, **changes))
    assert len(found) == len(LABELS)
    return found[[own.name for own in LABELS].index(label)]


def test_the_labels_and_their_strengths_in_order() -> None:
    assert CANDIDATES == {
        "connectivity cap": (55, 40, 20),
        "partner concentration": (0.25, 0.50, 0.75),
        "self-reported share": (0.25, 0.50, 0.75),
        "faster inactivity": (0.02, 0.04, 0.08),
        "leaning misses": (0.25, 0.50, 0.75),
        "change-point flag": (55, 40, 20),
        "all together": (None,),
    }
    names = [label.name for label in LABELS]
    assert len(names) == len(set(names)) == 22
    assert names[:4] == [
        PRESENT,
        "connectivity cap, 55",
        "connectivity cap, 40",
        "connectivity cap, 20",
    ]
    assert names[-3:] == ["all together", "RD alone", "matches"]
    assert [label.candidate for label in LABELS].count(None) == 3


def test_without_anything_unusual_only_inactivity_changes_the_label() -> None:
    found = dict(zip((label.name for label in LABELS), label_values(FACTS), strict=True))
    faster = {f"faster inactivity, {d:.2f}" for d in (0.02, 0.04, 0.08)}
    for name, own in found.items():
        if name not in faster | {"all together", "RD alone", "matches"}:
            assert own == 80, name
    assert [value(f"faster inactivity, {d}") for d in ("0.02", "0.04", "0.08")] == [75, 70, 50]
    assert value("all together") == 70
    assert value("RD alone") == 88
    assert value("matches") == 40
    assert value("matches", matches=130) == 100


@pytest.mark.parametrize(
    ("label", "unusual"), [("connectivity cap", "connected"), ("change-point flag", "flagged")]
)
def test_a_cap_is_a_highest_value_and_no_factor(label: str, unusual: str) -> None:
    change = {unusual: unusual == "flagged"}
    for cap in (55, 40, 20):
        assert value(f"{label}, {cap}", **change) == cap
        assert value(f"{label}, {cap}", present=10.0, **change) == 10


def test_partner_concentration() -> None:
    # At a share of 0.625 half of the strength applies.
    for strength in (0.25, 0.50, 0.75):
        name = f"partner concentration, {strength:.2f}"
        assert value(name, partner_share=0.625) == pytest.approx(80 * (1 - strength / 2))
        assert value(name, partner_share=1.0) == pytest.approx(80 * (1 - strength))
        assert value(name, partner_share=0.1) == 80
        assert value(name, partner_share=1.0, matches=4) == 80
        assert value(name, partner_share=1.0, matches=5) < 80


def test_self_reported_share() -> None:
    for strength in (0.25, 0.50, 0.75):
        name = f"self-reported share, {strength:.2f}"
        assert value(name, self_reported_share=0.4) == pytest.approx(80 * (1 - 0.4 * strength))


def test_leaning_misses_in_either_direction() -> None:
    for strength in (0.25, 0.50, 0.75):
        name = f"leaning misses, {strength:.2f}"
        for sign in (1, -1):
            assert value(name, lean=sign * 1.0) == 80
            assert value(name, lean=sign * 2.0) == pytest.approx(80 * (1 - strength / 2))
            assert value(name, lean=sign * 3.0) == pytest.approx(80 * (1 - strength))
            assert value(name, lean=sign * 4.0) == pytest.approx(80 * (1 - strength))
        assert value(name, lean=None) == 80


def test_all_together_takes_the_three_factors_and_then_the_lower_cap() -> None:
    three = {"partner_share": 0.625, "self_reported_share": 0.4, "lean": 2.0}
    assert value("all together", **three) == pytest.approx(70 * 0.75 * 0.8 * 0.75)
    assert value("all together", connected=False) == 40
    assert value("all together", flagged=True) == 40
    low = {"connected": False, "flagged": True, "self_reported_share": 1.0}
    assert value("all together", **low) == 35


# A player's history


def of(misses: list[float]) -> History:
    history = History()
    for miss in misses:
        history.add(miss, "A", self_reported=False)
    return history


def test_the_lean_is_the_sum_over_the_root_of_the_squares_of_the_last_20() -> None:
    assert of([0.1] * 4).lean is None
    assert of([0.1] * 5).lean == pytest.approx(math.sqrt(5))
    assert of([-0.1] * 9).lean == pytest.approx(-3)
    assert of([0.3, -0.1, -0.1, -0.1, 0.4]).lean == pytest.approx(0.4 / math.sqrt(0.28))
    assert of([0.0] * 6).lean == 0
    # 20 later misses push out an early one.
    assert of([0.9, *([0.1, -0.1] * 10)]).lean == pytest.approx(0)


def test_the_most_frequent_partner_and_the_self_reported_share() -> None:
    history = History()
    for partner, self_reported in (("A", True), ("B", False), ("A", True), ("C", True)):
        history.add(0.0, partner, self_reported=self_reported)
    assert history.partner_share == 0.5
    assert history.self_reported_share == 0.75


def test_the_flag_goes_up_above_6_and_stays_for_10_matches() -> None:
    # x is 2.25, so a sum gains 2 a match: 2, 4, 6, and only then more than 6.
    miss = 0.18 * 2.25
    for sign in (1, -1):
        assert not of([sign * miss] * 3).flagged
        assert of([sign * miss] * 4).flagged
        assert of([sign * miss] * 4 + [0.0] * 9).flagged
        assert not of([sign * miss] * 4 + [0.0] * 10).flagged


def test_the_sums_start_again_after_a_flag_and_a_new_one_counts_anew() -> None:
    miss = 0.18 * 2.25
    history = of([miss] * 4)
    assert (history.up, history.down) == (0, 0)
    again = of([miss] * 8)  # a second flag on the last match
    for _ in range(9):
        again.add(0.0, "A", self_reported=False)
    assert again.flagged
    again.add(0.0, "A", self_reported=False)
    assert not again.flagged


def test_a_sum_falls_by_a_quarter_a_match_and_never_below_0() -> None:
    history = of([0.18, 0.0])
    assert history.up == pytest.approx(0.5)
    assert history.down == 0
    history = of([-0.36])
    assert (history.up, history.down) == (0, pytest.approx(1.75))


# What the engine says


def game(a: Team, b: Team, points: tuple[int, int], sequence: int = 0, kind: str = "league"):
    return entered_match(0, sequence, a, b, (points,), MatchType(kind))


def test_a_miss_is_measured_from_the_prediction_before_the_match() -> None:
    live = LabelEngine(CFG)
    # New players are expected to share the points.
    live.record(game(("A", "B"), ("C", "D"), (11, 0)))
    assert [live.history[p].misses[-1] for p in "ABCD"] == [0.5, 0.5, -0.5, -0.5]
    # Two winners are now expected to win more than half, and no more than before the match.
    teams = (("A", "B"), ("C", "D"))
    for at, points in ((1, (11, 5)), (2, (3, 11))):
        expected = live._engine.predict_point_share(*teams, RatingFormat.DOUBLES)
        assert expected > 0.51
        live.record(game(*teams, points, at))
        miss = points[0] / sum(points) - expected
        for player, sign in (("A", 1), ("B", 1), ("C", -1), ("D", -1)):
            assert live.history[player].misses[-1] == pytest.approx(sign * miss, abs=1e-5)


def test_a_match_that_the_engine_declines_leaves_no_trace() -> None:
    live = LabelEngine(CFG)
    for at in range(6):
        live.record(game(("A", "B"), ("C", "D"), (11, 5), at, "self_reported"))
    assert live.played("A") == len(live.history["A"].misses) == 4
    assert live.history["A"].self_reported_share == 1


def test_the_facts_are_those_of_the_engine() -> None:
    league = play_labelled(LabelWorld("c", Event.CLOSED_GROUP, group_mean=3.0), 5, 0, 12)
    live = LabelEngine(CFG)
    capped = LabelEngine(replace(CFG, connectivity_reliability_cap=40))
    away = 0
    for at, night in enumerate(league.nights):
        for match in night:
            live.record(match)
            capped.record(match)
        day = night_date(at)
        for player in (*league.regulars, *league.special):
            state = live.state(player)
            facts = live.facts(player, day)
            if state is None:
                assert facts is None
                continue
            summary = live.summary(player, day)
            assert facts.present == reliability(state, CFG, day)
            assert facts.matches == state.matches_played
            assert facts.self_reported_share == pytest.approx(
                1 - state.verified_matches_played / state.matches_played
            )
            assert facts.certainty == pytest.approx(100 * (0.8 - summary.rd) / 0.7, abs=0.01)
            for growth, faster in zip((0.02, 0.04, 0.08), facts.faster, strict=True):
                own = replace(CFG, rd_growth_per_day=growth)
                assert faster == reliability(state, own, day)
            away += state.last_played < day
            if state.last_played == day:
                # So faster inactivity can only matter while a player has no counted match.
                assert set(facts.faster) == {facts.present}
            if at < 2:
                # Nobody is tied to enough others yet, so the cap holds the regulars too.
                assert not facts.connected
            # The cap is the engine's own, and it changes nothing but what is shown.
            assert capped.state(player) == state
            if state.verified_matches_played >= 3:
                shown = capped.reliability(player, day)
                assert (
                    shown
                    == dict(
                        zip((label.name for label in LABELS), label_values(facts), strict=True)
                    )["connectivity cap, 40"]
                )
    assert away
    connected = [live.facts(p, day).connected for p in league.special if live.state(p)]
    assert not any(connected)
    assert all(live.facts(p, day).connected for p in league.regulars)
    teams = (league.regulars[:2], league.special[:2])
    assert live._engine.predict_point_share(
        *teams, RatingFormat.DOUBLES
    ) == capped._engine.predict_point_share(*teams, RatingFormat.DOUBLES)


def test_a_player_at_the_floor_falls_to_a_certainty_of_60_after_84_days_at_0_04() -> None:
    live = LabelEngine(CFG)
    for at in range(120):
        live.record(game(("A", "B"), ("C", "D"), (11, 9), at))
    assert live.state("A").rd == pytest.approx(CFG.rd_min)
    variety = 0.6 + 0.4 * 3 / 12
    later = live.facts("A", night_date(0) + timedelta(days=84))
    assert later.faster[1] == pytest.approx(60 * variety, abs=0.2)
