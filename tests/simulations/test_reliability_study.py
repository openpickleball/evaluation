# SPDX-License-Identifier: AGPL-3.0-or-later
"""The readings, the mappings, the measures and the design of the study of reliability."""

import math
import os
import statistics
import subprocess
import sys
from collections import defaultdict
from functools import cache

import pytest
from open_engine import reliability

from open_evaluation.intervals import Interval
from open_evaluation.simulations import reliability_study as study
from open_evaluation.simulations.label_leagues import Event, LabelWorld, play_labelled
from open_evaluation.simulations.labels import LABELS, PRESENT, RD_ALONE
from open_evaluation.simulations.league import night_date
from open_evaluation.simulations.rating import LiveEngine
from open_evaluation.simulations.reliability_study import (
    FALL,
    GAIN,
    REGULARS,
    SPECIAL,
    STATED,
    WORLDS,
    Finding,
    Pool,
    Reading,
    add_up,
    comparisons_in,
    fit,
    judge,
    kind_look,
    mean_loss,
    pick,
    readings,
    rows_of_world,
    stated_differences,
    step_differences,
)
from open_evaluation.simulations.study import ALPHA, StudySizes, paired_interval

NAMES = [label.name for label in LABELS]


# The design


def test_the_seed_the_sizes_and_the_bars_are_those_of_the_plan() -> None:
    # The seed is spelled backwards, so that no test holds it.
    assert str(study.SEED)[::-1] == "72216202"
    assert StudySizes(tuning=100, test=400, nights=26) == study.SIZES
    assert (study.FALL_BAR, study.STATED_BAR, study.GAIN_BAR) == (0.02, 0.05, 0.002)
    assert study.LEAST_LEAGUES == 50
    assert study.BIN_STARTS == (0, 20, 40, 60, 80, 90, 100)
    assert (study.CLOSE, study.FAR, study.STRONG_LEAN) == (0.25, 0.4, 2)
    assert study.CHECKPOINTS == {Event.TANKING: (18, 26), Event.FABRICATED: (5, 10, 26)}
    assert ALPHA == 0.05


def test_the_worlds_are_those_of_the_plan() -> None:
    assert (
        LabelWorld("steady"),
        LabelWorld("drift", step_sd=0.05),
        LabelWorld("shock", Event.SHOCK),
        LabelWorld("improvers", Event.IMPROVERS),
        LabelWorld("newcomers", Event.NEWCOMERS),
        LabelWorld("closed group", Event.CLOSED_GROUP, group_mean=3.0),
        LabelWorld("fixed pairs", Event.FIXED_PAIRS),
        LabelWorld("tanking", Event.TANKING),
        LabelWorld("fabricated", Event.FABRICATED),
        LabelWorld("breaks", Event.BREAKS),
        LabelWorld("self-reporters", Event.SELF_REPORTERS, self_reported_form_sd=1.2),
    ) == study.SCENARIOS
    assert (
        LabelWorld("less noise", form_sd=0.3),
        LabelWorld("more noise", form_sd=1.2),
        LabelWorld("fast drift", step_sd=0.10),
        LabelWorld("wider skill", skill_sd=0.8),
        LabelWorld("closed group, same level", Event.CLOSED_GROUP, group_mean=3.8),
    ) == study.OTHER_ASSUMPTIONS
    assert (*study.SCENARIOS, *study.OTHER_ASSUMPTIONS) == WORLDS


def test_the_correction_is_for_2113_comparisons() -> None:
    assert len(study.cells(WORLDS)) == 26
    assert comparisons_in(WORLDS) == 2113


# Readings


@cache
def read(event: Event | None, nights: int = 26) -> list[Reading]:
    world = LabelWorld("test", event, group_mean=3.0)
    return list(readings(play_labelled(world, 5, 0, nights)))


def test_a_reading_is_a_player_on_a_night_after_their_first_match() -> None:
    found = read(None, 10)
    by_player = defaultdict(list)
    for reading in found:
        by_player[reading.player].append(reading)
    assert {reading.kind for reading in found} == {REGULARS}
    for own in by_player.values():
        nights = [reading.night for reading in own]
        # Every night after the first one, also a night on which the player was absent.
        assert nights == list(range(nights[0], 11))
        assert own[0].matches >= 1
    assert any(
        before.matches == after.matches
        for own in by_player.values()
        for before, after in zip(own, own[1:], strict=False)
    )


def test_a_special_player_counts_only_from_the_start_of_the_event() -> None:
    found = read(Event.SHOCK)
    special = [reading for reading in found if reading.kind == SPECIAL]
    assert {reading.player for reading in special} == {"P01", "P02", "P03", "P04"}
    assert {reading.night for reading in special} == set(range(14, 27))
    regulars = {reading.player for reading in found if reading.kind == REGULARS}
    assert regulars and not regulars & {reading.player for reading in special}


def test_the_reference_is_the_mean_of_the_regulars_alone() -> None:
    # A closed group is rated far too high here, so it would move a reference with it in.
    by_night = defaultdict(list)
    for reading in read(Event.CLOSED_GROUP):
        if reading.kind == REGULARS:
            by_night[reading.night].append(reading.error)
    full = [errors for errors in by_night.values() if len(errors) == 28]
    assert full
    for errors in full:
        assert statistics.fmean(errors) == pytest.approx(0, abs=1e-9)
    late = [r.error for r in read(Event.CLOSED_GROUP) if r.kind == SPECIAL and r.night > 20]
    assert statistics.fmean(late) > 0.3


def test_the_other_error_is_the_rating_minus_true_skill() -> None:
    by_night = defaultdict(set)
    for reading in read(Event.CLOSED_GROUP):
        by_night[reading.night].add(round(reading.raw_error - reading.error, 9))
    assert all(len(offsets) == 1 for offsets in by_night.values())
    assert any(abs(offset) > 0.05 for offsets in by_night.values() for offset in offsets)


@pytest.mark.parametrize("event", [None, *Event])
def test_every_reading_of_every_world_is_what_the_engine_and_the_league_say(
    event: Event | None,
) -> None:
    # Fifteen nights, so that every event has started. Everybody's skill drifts.
    world = LabelWorld("test", event, step_sd=0.05, group_mean=3.0)
    league = play_labelled(world, 5, 1, 15)
    first, starts = {
        None: (0, 1),
        Event.SHOCK: (4, 14),
        Event.IMPROVERS: (4, 9),
        Event.NEWCOMERS: (0, 10),
        Event.CLOSED_GROUP: (0, 1),
        Event.FIXED_PAIRS: (0, 1),
        Event.TANKING: (2, 14),
        Event.FABRICATED: (4, 1),
        Event.BREAKS: (4, 11),
        Event.SELF_REPORTERS: (8, 1),
    }[event]
    pool = [f"P{number:02d}" for number in range(1, 29)]
    regulars = pool[first:]
    live = LiveEngine(study.BASE.cfg)
    expected = {}
    for night, (matches, skill) in enumerate(zip(league.nights, league.skill, strict=True), 1):
        for match in matches:
            live.record(match)
        raw = {player: live.truth_rating(player) - skill[player] for player in skill}
        # Regulars who have not played yet are in the reference too.
        reference = statistics.fmean(raw[player] for player in regulars)
        for player in skill:
            state = live.state(player)
            if state is None or (player not in regulars and night < starts):
                continue
            shown = live.reliability(player, night_date(night - 1))
            earned = reliability(state, study.BASE.cfg, night_date(night - 1))
            expected[night, player] = (
                REGULARS if player in regulars else SPECIAL,
                pytest.approx(raw[player] - reference, abs=1e-9),
                pytest.approx(raw[player], abs=1e-9),
                state.matches_played,
                state.verified_matches_played,
                shown < earned,
            )
    found = {
        (r.night, r.player): (r.kind, r.error, r.raw_error, r.matches, r.verified, r.held)
        for r in readings(league)
    }
    assert found == expected
    if event is Event.SELF_REPORTERS:
        assert any(held for *_, held in found.values())


# Sums and mappings


def reading(label: float, error: float, **changes: object) -> Reading:
    values = {
        "night": 1,
        "player": "P01",
        "kind": REGULARS,
        "error": error,
        "raw_error": error + 0.1,
        "labels": (label,) * len(LABELS),
        "matches": 5,
        "verified": 3,
        "held": False,
        "lean": None,
    }
    return Reading(**{**values, **changes})


def test_a_league_is_summed_by_whole_labels_with_absolute_errors() -> None:
    found = add_up([reading(59.9, -0.3), reading(59.0, 0.1), reading(100.0, -0.5)], 0)
    assert found.keys() == {59, 100}
    assert found[59] == pytest.approx((2, 0.4, 0.1))
    assert found[100] == pytest.approx((1, 0.5, 0.25))


def filled(**values: float) -> Pool:
    """One league with one reading of a given error at each knot."""
    pool = Pool()
    pool.add({int(knot[1:]): (1, error, error**2) for knot, error in values.items()})
    return pool


def test_a_mapping_never_rises_and_fills_what_is_empty_from_below() -> None:
    mapping = fit(filled(k10=0.5, k20=0.2, k30=0.4, k40=0.1))
    assert len(mapping) == 101
    # 0.2 and 0.4 violate the order, so both get their mean.
    assert mapping[10] == mapping[19] == 0.5
    assert mapping[20] == mapping[30] == mapping[39] == pytest.approx(0.3)
    assert mapping[40] == mapping[100] == 0.1
    # Below the lowest knot with a reading, its value holds.
    assert mapping[0] == mapping[9] == 0.5


def test_pooling_goes_back_as_far_as_it_has_to() -> None:
    mapping = fit(filled(k1=0.3, k2=0.2, k3=0.7))
    assert mapping[1] == mapping[2] == mapping[3] == pytest.approx(0.4)
    assert fit(filled(k1=0.3, k2=0.3, k3=0.1))[:4] == pytest.approx((0.3, 0.3, 0.3, 0.1))


def test_every_league_weighs_the_same_whatever_its_readings() -> None:
    pool = Pool()
    pool.add({50: (1, 0.1, 0.01)})
    pool.add({50: (9, 9 * 0.5, 9 * 0.25)})
    assert fit(pool)[50] == pytest.approx(0.3)
    # Within a league every reading weighs the same.
    pool = Pool()
    pool.add({50: (3, 0.3, 0.03), 60: (1, 0.9, 0.81)})
    assert fit(pool)[50] == fit(pool)[60] == pytest.approx((0.3 + 0.9) / 4)


def test_pools_of_worlds_add_up() -> None:
    first, second = filled(k5=0.4), filled(k5=0.2)
    assert fit(Pool.of([first, second]))[5] == pytest.approx(0.3)
    assert Pool.of([first, second]).leagues == 2


def test_the_loss_is_the_mean_squared_distance_from_the_mapping() -> None:
    sums = add_up([reading(10, 0.5), reading(10, -0.1), reading(90, 0.2)], 0)
    mapping = [0.3] * 50 + [0.1] * 51
    expected = ((0.5 - 0.3) ** 2 + (0.1 - 0.3) ** 2 + (0.2 - 0.1) ** 2) / 3
    assert mean_loss(sums, mapping) == pytest.approx(expected)
    pool = Pool()
    pool.add(sums)
    assert pool.loss(mapping) == pytest.approx(expected)


def test_the_lowest_loss_is_picked_and_the_first_in_a_tie() -> None:
    losses = {label.name: 0.05 for label in LABELS}
    losses["connectivity cap, 20"] = 0.04
    losses["leaning misses, 0.50"] = losses["leaning misses, 0.75"] = 0.03
    picks = pick([losses[name] for name in NAMES])
    assert picks == {
        "connectivity cap": "connectivity cap, 20",
        "partner concentration": "partner concentration, 0.25",
        "self-reported share": "self-reported share, 0.25",
        "faster inactivity": "faster inactivity, 0.02",
        "leaning misses": "leaning misses, 0.50",
        "change-point flag": "change-point flag, 55",
        "all together": "all together",
    }


# The measures


def test_a_step_is_the_error_of_the_lower_bin_minus_that_of_the_higher() -> None:
    leagues = [
        add_up([reading(10, 0.5), reading(19.9, 0.3), reading(20, 0.1), reading(95, 0.2)], 0),
        add_up([reading(99.9, -0.4), reading(100, 0.1)], 0),
        add_up([reading(20, 0.1), reading(40, 0.4)], 0),
    ]
    found = step_differences(leagues)
    assert [len(own) for own in found] == [1, 1, 0, 0, 0, 1]
    assert found[0] == pytest.approx([0.3])
    assert found[1] == pytest.approx([-0.3])
    assert found[5] == pytest.approx([0.3])


def test_the_stated_error_is_taken_from_the_observed_one() -> None:
    mapping = [knot / 1000 for knot in range(101)]
    leagues = [
        add_up([reading(10, 0.5), reading(12, -0.3), reading(100, 0.1)], 0),
        add_up([reading(100, 0.3)], 0),
    ]
    found = stated_differences(leagues, mapping)
    assert [len(own) for own in found] == [1, 0, 0, 0, 0, 0, 2]
    assert found[0] == pytest.approx([(0.49 + 0.288) / 2])
    assert found[6] == pytest.approx([0.0, 0.2])


def found(estimate: float, low: float, high: float) -> Finding:
    # The plain interval would settle everything, so a verdict from it is wrong here.
    return Finding(100, Interval(estimate, estimate, estimate), Interval(estimate, low, high))


@pytest.mark.parametrize(
    ("bar", "words"),
    [
        (0.02, FALL),
        (0.05, STATED),
        (0.002, GAIN),
    ],
)
def test_a_verdict_at_and_on_both_sides_of_its_bar(bar: float, words: study.Words) -> None:
    assert words.bar == bar
    tiny = bar / 100
    for sign, clear in ((1, words.above), (-1, words.below)):

        def of(estimate: float, near: float, far: float, sign: int = sign) -> str:
            low, high = sorted((sign * near, sign * far))
            return judge(found(sign * estimate, low, high), words)

        assert of(bar, tiny, 2 * bar) == clear
        assert of(bar - tiny, tiny, 2 * bar) == study.NOT_SETTLED
        assert of(bar, 0, 2 * bar) == study.NOT_SETTLED
        assert of(bar - tiny, tiny, bar) == words.within
        assert of(bar - tiny, tiny, bar + tiny) == study.NOT_SETTLED
        # The first that fits: a clear difference at the bar is never small.
        assert of(bar, bar, bar) == clear
    assert judge(Finding(49, None, None), words) == study.TOO_FEW


def test_the_words_of_the_verdicts() -> None:
    assert FALL.every == (
        "falls",
        "rises",
        "no material difference",
        "not settled",
        "too few leagues",
    )
    assert STATED.every == (
        "stated error too small",
        "stated error too large",
        "holds",
        "not settled",
        "too few leagues",
    )
    assert GAIN.every == (
        "better",
        "worse",
        "no material difference",
        "not settled",
        "too few leagues",
    )


def test_a_finding_has_a_plain_and_a_corrected_interval_from_50_leagues_on() -> None:
    values = [0.01 * (at % 7) for at in range(50)]
    own = study.finding(values, 2113)
    assert own == Finding(
        50, paired_interval(values, 0.025), paired_interval(values, 0.05 / 2113 / 2)
    )
    assert own.corrected.low < own.interval.low
    assert study.finding(values[:49], 2113) == Finding(49, None, None)
    assert study.finding([], 2113) == Finding(0, None, None)


# What is kept of a league, for information


def test_the_information_about_one_kind_of_player() -> None:
    own = [
        reading(59.0, 0.2, held=False, lean=2.0),  # rated too high, and yet better than predicted
        reading(70.0, -0.4, held=True, verified=2, lean=2.5),
        reading(70.0, 0.4, held=False, lean=-3.0),
        reading(100.0, 0.1, held=False, lean=1.9),
        reading(100.0, -0.5, held=False, lean=2.0),
    ]
    look = kind_look(own)
    assert look.readings == 5
    assert [None if at is None else at.readings for at in look.bins] == [
        None,
        None,
        1,
        2,
        None,
        None,
        2,
    ]
    assert look.bins[6].close == 0.5
    assert look.bins[6].raw_error == pytest.approx((0.2 + 0.4) / 2)
    assert look.bins[3].raw_error == pytest.approx((0.3 + 0.5) / 2)
    assert look.held == pytest.approx(0.2)
    assert look.held_error == pytest.approx(0.4)
    assert look.free_error == pytest.approx(0.3)
    assert look.free_error_from_60 == pytest.approx(1 / 3)
    # Three of the five are at 60 or more with 3 verified matches, and two of three far off.
    assert look.established[0] == pytest.approx(0.6)
    assert look.far_established[0] == pytest.approx(2 / 3)
    assert look.leans == 4
    assert look.leans_to_error == pytest.approx(3 / 4)


def test_the_first_night_at_a_label_and_never() -> None:
    own = [
        reading(50, 0, night=1, matches=3),
        reading(65, 0, night=2, matches=6, verified=2),
        reading(55, 0, night=3, matches=6, verified=2),
        reading(70, 0, night=4, matches=9),
        reading(95, 0, night=2, player="P02", matches=4, verified=0),
    ]
    reached = study.first_reached(own, ("P01", "P02", "P03"))
    assert reached[0] == ((6, 4, math.inf), (math.inf, 4, math.inf), (9, math.inf, math.inf))


def test_a_median_of_never_is_not_reached() -> None:
    row = study.reach_row("w", PRESENT, "60", [3, 5, math.inf])
    assert (row.median, row.share) == (5, pytest.approx(2 / 3))
    row = study.reach_row("w", PRESENT, "60", [3, math.inf, math.inf])
    assert (row.median, row.share) == (None, pytest.approx(1 / 3))
    # With an even number, the median lies between a player who got there and one who didn't.
    assert study.reach_row("w", PRESENT, "60", [3, math.inf]).median is None


def test_the_honest_twin_of_a_league_has_the_same_draws() -> None:
    world = LabelWorld("tanking", Event.TANKING)
    own, twin = (
        list(readings(play_labelled(world, 5, 0, 18, honest=honest))) for honest in (False, True)
    )
    moved = study.moved_labels(own, world, 5, 0, 18)
    expected = [
        statistics.fmean(r.labels[at] for r in own if r.kind == SPECIAL and r.night == 18)
        - statistics.fmean(r.labels[at] for r in twin if r.kind == SPECIAL and r.night == 18)
        for at in range(len(LABELS))
    ]
    assert moved.keys() == {18}
    assert moved[18] == pytest.approx(expected)
    # The two leagues have the same matches, so what only counts them can't move.
    assert moved[18][NAMES.index("matches")] == 0
    assert moved[18][NAMES.index(RD_ALONE)] == 0
    assert any(moved[18])
    # Another league has another twin, and most worlds have none.
    assert study.moved_labels(own, world, 5, 1, 18) != moved
    assert study.moved_labels(own, LabelWorld("shock", Event.SHOCK), 5, 0, 18) == {}


def test_the_honest_twin_of_a_fabricated_league_has_nothing_made_up() -> None:
    world = LabelWorld("fabricated", Event.FABRICATED)
    own, twin = (
        list(readings(play_labelled(world, 5, 2, 10, honest=honest))) for honest in (False, True)
    )
    moved = study.moved_labels(own, world, 5, 2, 10)
    assert moved.keys() == {5, 10}
    for night, found in moved.items():
        for at, difference in enumerate(found):
            totals = [
                math.fsum(r.labels[at] for r in side if r.kind == SPECIAL and r.night == night)
                for side in (own, twin)
            ]
            assert difference == pytest.approx((totals[0] - totals[1]) / 4)
    assert moved[5][NAMES.index("matches")] > 0


def test_a_player_without_a_match_has_a_label_of_0() -> None:
    own = [reading(40, 0, night=5, player="P01")]
    assert study.label_differences(own, [], ("P01", "P02"), 5)[0] == 20


# A whole run, on made-up leagues


def constant(error: float, by_label: dict[str, float] | None = None) -> list[Reading]:
    """A league with two readings, of which a label can move the first to another knot."""
    moved = by_label or {}
    low = tuple(moved.get(name, 50.0) for name in NAMES)
    return [reading(0, error, labels=low), reading(0, 0.1, labels=(50.0,) * len(NAMES))]


@pytest.fixture
def made_up_leagues(monkeypatch: pytest.MonkeyPatch) -> study.ReliabilityResults:
    """Steady errors of 0.3, drift errors of 0.5, and 1.1 in every test league of both.

    On the tuning leagues only the cap at 40 sets the reading with the large error apart, and
    on the test leagues only the one at 20.
    """
    size = StudySizes(tuning=2, test=60, nights=26)

    def made(world: LabelWorld, seed: int, number: int, nights: int) -> list[Reading]:
        tuning = number < size.tuning
        apart = "connectivity cap, 40" if tuning else "connectivity cap, 20"
        error = (0.3 if world.name == "steady" else 0.5) if tuning else 1.1
        return constant(error, {apart: 30.0})

    monkeypatch.setattr(study, "SCENARIOS", study.SCENARIOS[:2])
    monkeypatch.setattr(study, "OTHER_ASSUMPTIONS", ())
    monkeypatch.setattr(study, "read_league", made)
    return study.run_reliability(5, size, 1)


def test_mappings_come_from_the_tuning_leagues_alone(
    made_up_leagues: study.ReliabilityResults,
) -> None:
    mappings = made_up_leagues.mappings
    assert mappings.own["steady"][50] == pytest.approx(0.2)
    assert mappings.own["drift"][50] == pytest.approx(0.3)
    assert mappings.pooled[0][50] == pytest.approx(0.25)
    capped = mappings.pooled[NAMES.index("connectivity cap, 40")]
    assert (capped[30], capped[50]) == (pytest.approx(0.4), pytest.approx(0.1))


def test_the_strength_is_picked_on_the_tuning_leagues(
    made_up_leagues: study.ReliabilityResults,
) -> None:
    assert made_up_leagues.picks["connectivity cap"] == "connectivity cap, 40"
    losses = dict(zip(NAMES, made_up_leagues.tuning_losses, strict=True))
    # 0.3 and 0.5 around 0.4, and 0.1 exactly.
    assert losses["connectivity cap, 40"] == pytest.approx(0.005)


def test_each_mapping_states_its_own_error(made_up_leagues: study.ReliabilityResults) -> None:
    stated = {
        (row.world, row.mapping): row.finding.interval.estimate
        for row in made_up_leagues.stated
        if row.bin == 2
    }
    assert stated == {
        ("steady", "steady"): pytest.approx(0.6 - 0.2),
        ("steady", "pooled"): pytest.approx(0.6 - 0.25),
        ("drift", "steady"): pytest.approx(0.6 - 0.2),
        ("drift", "pooled"): pytest.approx(0.6 - 0.25),
    }


def test_every_label_is_scored_with_its_own_mapping(
    made_up_leagues: study.ReliabilityResults,
) -> None:
    # The cap at 40 leaves both test readings at 50, where its own mapping says 0.1.
    gains = {
        (row.world, row.label, row.against): row.finding.interval.estimate
        for row in made_up_leagues.gains
    }
    present = ((1.1 - 0.25) ** 2 + (0.1 - 0.25) ** 2) / 2
    capped = ((1.1 - 0.1) ** 2 + (0.1 - 0.1) ** 2) / 2
    for world in ("steady", "drift", study.OVERALL):
        for against in (PRESENT, "RD alone", "matches"):
            assert gains[world, "connectivity cap, 40", against] == pytest.approx(present - capped)


def test_every_comparison_of_the_design_is_made_once(
    made_up_leagues: study.ReliabilityResults,
) -> None:
    found = made_up_leagues
    assert found.compared == comparisons_in(study.SCENARIOS)
    assert len(found.steps) + len(found.stated) + len(found.gains) == found.compared
    assert found.compared == 2 * (6 + 14 + 59) + 59


def test_all_scenarios_are_paired_by_the_number_of_the_league() -> None:
    first, second = [0.1, 0.2, 0.3], [0.3, 0.2, 0.4]
    assert study.over_scenarios([first, second]) == pytest.approx([0.2, 0.2, 0.35])


def test_a_verdict_of_the_run_uses_the_bar_of_its_measure() -> None:
    def looks(own: list[Reading]) -> list[study.LeagueLook]:
        return [study.look(own, ("P01",), {}) for _ in range(60)]

    fit_ = tuple(0.0 for _ in range(101))
    # The label of 100 is off by 0.03, and that of 95 by 0.06: a fall of 0.03.
    own = [reading(95, 0.06), reading(100, 0.03)]
    mappings = study.Mappings(own={"steady": fit_}, pooled=(fit_,) * len(LABELS))
    rows = rows_of_world(LabelWorld("steady"), looks(own), mappings, 2113)
    assert {row.verdict for row in rows.steps if row.finding.leagues} == {"falls"}
    assert {(row.bin, row.verdict) for row in rows.stated if row.finding.leagues} == {
        (5, "stated error too small"),
        (6, "holds"),
    }
    # Another mapping makes one label worse by 0.0015, and another by 0.0025.
    losses = {"connectivity cap, 55": 0.0015, "connectivity cap, 40": 0.0025}
    own = [reading(100, 0.0)]
    pooled = tuple(tuple([losses.get(name, 0.0) ** 0.5] * 101) for name in NAMES)
    mappings = study.Mappings(own={"steady": fit_}, pooled=pooled)
    rows = rows_of_world(LabelWorld("steady"), looks(own), mappings, 2113)
    verdicts = {row.label: row.verdict for row in rows.gains if row.against == PRESENT}
    assert verdicts["connectivity cap, 55"] == "no material difference"
    assert verdicts["connectivity cap, 40"] == "worse"


_PRINT_LEAGUES = """
from open_evaluation.simulations import reliability_study as s
from open_evaluation.simulations.label_leagues import Event, LabelWorld, play_labelled
for event in (None, *Event):
    own = play_labelled(LabelWorld("w", event, step_sd=0.05), 5, 0, 12)
    print([(m.team_a, m.team_b, m.games, m.match_type) for night in own.nights for m in night])
    print(own.skill)
own = s.read_league(LabelWorld("c", Event.CLOSED_GROUP, group_mean=3.0), 5, 0, 8)
print([(r.player, r.error, r.labels) for r in own])
"""


def test_no_league_depends_on_the_hash_seed() -> None:
    printed = {
        subprocess.run(
            [sys.executable, "-c", _PRINT_LEAGUES],
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for seed in ("1", "2")
    }
    assert len(printed) == 1 and len(printed.pop()) > 1000
