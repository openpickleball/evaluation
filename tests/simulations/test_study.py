# SPDX-License-Identifier: AGPL-3.0-or-later
import math
import statistics
from collections.abc import Callable
from dataclasses import replace
from functools import cache, partial

import pytest
from open_engine import (
    Config,
    MatchType,
    RatingEngine,
    RatingFormat,
    calibrate_win_probability,
    match_win_probability,
)

from open_evaluation.intervals import Interval
from open_evaluation.metrics import brier, log_loss
from open_evaluation.simulations.league import GAME
from open_evaluation.simulations.noisy_league import (
    INSIDE,
    OUTSIDERS,
    Assumption,
    Population,
    foursome,
    play_noisy,
)
from open_evaluation.simulations.rating import DEFAULTS, V1
from open_evaluation.simulations.study import (
    A_GRID,
    BASES,
    PLAYED,
    EndError,
    Means,
    Part,
    Setting,
    SimulatedLeague,
    StudyResults,
    StudySizes,
    Verdict,
    World,
    _contrast,
    _test,
    _Tested,
    _TestTask,
    calibrated,
    comparisons_in,
    evidence,
    lowest,
    paired_interval,
    run_study,
    t_critical,
    verdict,
)

SMALL = StudySizes(tuning=2, test=3, nights=10)


def unchanged(cfg: Config) -> Config:
    return cfg


def lighter(cfg: Config) -> Config:
    return replace(cfg, match_weights={**cfg.match_weights, MatchType.SELF_REPORTED: 0.02})


def heavier(cfg: Config) -> Config:
    return replace(cfg, match_weights={**cfg.match_weights, MatchType.SELF_REPORTED: 1.0})


def world(name: str, population: Population, assumption: Assumption, *places: str) -> World:
    play = partial(play_noisy, scenario="study", population=population, assumption=assumption)
    return World(name, places, play)


EIGHT = Population("eight", 8)
GROUPED = Population("grouped", 8, 4, foursome, exhibitions=3)
# Half of the self-reported scores are entered for the wrong teams, so the reports say nothing.
NOISE = world("noise", EIGHT, Assumption("noise", self_reported_sd=0.0, wrong_share=0.5), PLAYED)
HONEST = world("honest", GROUPED, Assumption("honest"), INSIDE, OUTSIDERS)
SETTINGS = (
    Setting("present", unchanged),
    Setting("the same", unchanged),
    Setting("lighter", lighter),
    Setting("heavier", heavier),
)


def count_moments(league: SimulatedLeague) -> tuple[float, ...]:
    return (len(league.moments), league.moments[-1].true_share)


PARTS = (
    Part("first", (NOISE,), SETTINGS, count_moments),
    Part("second", (HONEST,), SETTINGS[:2], count_moments),
)


@cache
def small() -> StudyResults:
    return run_study(PARTS, 5, SMALL, 1)


# The t quantile, the interval and the verdict


@pytest.mark.parametrize(
    ("tail", "df", "value"),
    [
        # Printed tables of the t distribution.
        (0.025, 1, 12.706),
        (0.025, 2, 4.303),
        (0.025, 3, 3.182),
        (0.025, 10, 2.228),
        (0.005, 30, 2.750),
        (0.0005, 5, 6.869),
        (0.025, 120, 1.980),
    ],
)
def test_the_t_quantile_is_that_of_printed_tables(tail: float, df: int, value: float) -> None:
    assert t_critical(tail, df) == pytest.approx(value, abs=0.0005)


@pytest.mark.parametrize(
    ("tail", "df", "value"),
    [
        # From scipy.stats.t.isf, which this project does not install.
        (0.025, 199, 1.9719565442517537),
        (1e-5, 199, 4.369925952467257),
        (0.05 / 2544 / 2, 199, 4.374101497934766),
        (0.05 / 2544 / 2, 2, 225.5626298944787),
        (1e-5, 4, 23.332182700829275),
    ],
)
def test_the_t_quantile_holds_far_in_the_tail(tail: float, df: int, value: float) -> None:
    assert t_critical(tail, df) == pytest.approx(value, rel=1e-8)


def test_a_paired_interval_is_the_t_interval_of_the_mean() -> None:
    # Mean 2 and standard error 1/sqrt(3), with 2 degrees of freedom.
    found = paired_interval([1.0, 2.0, 3.0], 0.025)
    assert found.estimate == 2
    assert found.high - 2 == pytest.approx(4.302652729911275 / math.sqrt(3))
    assert 2 - found.low == pytest.approx(found.high - 2)


def test_equal_differences_have_an_interval_without_width() -> None:
    assert paired_interval([0.0] * 5, 0.025) == Interval(0, 0, 0)


def test_one_league_has_no_interval() -> None:
    with pytest.raises(ValueError, match="two leagues"):
        paired_interval([1.0], 0.025)


BELOW, ABOVE = math.nextafter(0.001, 0), math.nextafter(0.001, 1)


@pytest.mark.parametrize(
    ("estimate", "low", "high", "expected"),
    [
        (0.002, 0.0001, 0.004, Verdict.BETTER),
        (0.001, 1e-12, 0.002, Verdict.BETTER),
        (0.001, 0.0, 0.002, Verdict.NOT_SETTLED),
        (BELOW, 1e-12, 0.002, Verdict.NOT_SETTLED),
        (BELOW, 0.0005, 0.001, Verdict.NO_MATERIAL_DIFFERENCE),
        (0.0, -0.001, 0.001, Verdict.NO_MATERIAL_DIFFERENCE),
        (0.0, -0.001, ABOVE, Verdict.NOT_SETTLED),
        (0.0, -ABOVE, 0.001, Verdict.NOT_SETTLED),
        (0.0, 0.0, 0.0, Verdict.NO_MATERIAL_DIFFERENCE),
        (0.01, -0.001, 0.021, Verdict.NOT_SETTLED),
    ],
)
def test_the_verdict_at_and_beside_each_bound(
    estimate: float, low: float, high: float, expected: Verdict
) -> None:
    mirrored = {Verdict.BETTER: Verdict.WORSE}.get(expected, expected)
    assert verdict(Interval(estimate, low, high)) is expected
    assert verdict(Interval(-estimate, -high, -low)) is mirrored


# Calibration


def test_the_grid_of_calibrations() -> None:
    assert len(A_GRID) == 119
    assert (A_GRID[0], A_GRID[1], A_GRID[-1]) == (0.05, 0.075, 3.0)
    assert 1.0 in A_GRID


def test_the_calibrated_chance_is_that_of_the_engine() -> None:
    for chance in (0.0, 1e-7, 0.01, 0.3, 0.5, 0.77, 0.999, 1.0):
        clipped = min(max(chance, 1e-6), 1 - 1e-6)
        log_odds = math.log(clipped / (1 - clipped))
        for a in (0.05, 0.476, 1.0, 3.0):
            assert calibrated(log_odds, a) == calibrate_win_probability(chance, a)


def test_a_tie_picks_the_smaller_calibration() -> None:
    assert lowest([3.0, 1.0, 2.0, 1.0]) == 1


# Predictions


def grouped_league(nights: int = 4) -> SimulatedLeague:
    return HONEST.play(5, 0, nights)


def test_a_prediction_is_the_engine_s_before_it_knows_the_match() -> None:
    league = grouped_league()
    for base in BASES:
        engine = RatingEngine(base.cfg)
        expected = []
        for m in league.moments:
            share = engine.predict_point_share(m.team_a, m.team_b, RatingFormat.DOUBLES)
            chance = match_win_probability(share, GAME, 1)
            expected.append(chance if m.a_won else 1 - chance)
            if m.entered:
                assert engine.record(m.entered).counted is not None
        found = [calibrated(x, 1.0) for x in evidence(league, base.cfg)[0]]
        assert found == pytest.approx(expected, abs=1e-12)
        assert len(set(found)) > 20


def test_a_result_changes_no_prediction_up_to_its_own() -> None:
    league = grouped_league()
    at = next(i for i, m in enumerate(league.moments) if m.night == 1 and m.entered)
    changed = league.moments[at]
    assert changed.entered is not None
    score_a, score_b = changed.entered.games[0]
    entered = replace(changed.entered, games=((score_b, score_a),))
    moments = list(league.moments)
    moments[at] = replace(changed, entered=entered)
    before, _ = evidence(league, V1.cfg)
    after, _ = evidence(replace(league, moments=tuple(moments)), V1.cfg)
    assert after[: at + 1] == before[: at + 1]
    assert after[at + 1 :] != before[at + 1 :]


def test_a_match_that_was_never_played_has_no_prediction() -> None:
    league = play_noisy(
        5, 0, 2, scenario="x", population=EIGHT, assumption=Assumption("f", fabricators=4)
    )
    found, _ = evidence(league, V1.cfg)
    assert [x is None for x in found] == [m.place is None for m in league.moments]
    assert None in found


# The phases


def by_hand(
    league: SimulatedLeague, cfg: Config, a: float, place: str, night: Callable[[int], bool]
) -> tuple[float, float]:
    """The Brier score and the log loss of the settled matches, from the engine alone."""
    engine = RatingEngine(cfg)
    found = []
    for m in league.moments:
        chance = calibrate_win_probability(
            match_win_probability(
                engine.predict_point_share(m.team_a, m.team_b, RatingFormat.DOUBLES), GAME, 1
            ),
            a,
        )
        if m.place == place and m.settled and night(m.night):
            assert m.a_won is not None
            found.append((brier(chance, m.a_won), log_loss(chance, m.a_won)))
        if m.entered:
            engine.record(m.entered)
    return statistics.fmean(b for b, _ in found), statistics.fmean(x for _, x in found)


def test_the_calibration_has_the_lowest_pooled_score_on_the_tuning_leagues() -> None:
    results = small()
    leagues = [NOISE.play(5, number, SMALL.nights) for number in range(SMALL.tuning)]
    for base, setting in ((V1, SETTINGS[0]), (DEFAULTS, SETTINGS[2])):
        rated = [(x, evidence(x, setting.change(base.cfg))[0]) for x in leagues]
        sums = [
            math.fsum(
                (1 - calibrated(log_odds, a)) ** 2
                for league, found in rated
                for m, log_odds in zip(league.moments, found, strict=True)
                if m.settled and m.place == PLAYED
            )
            for a in A_GRID
        ]
        (fit,) = (
            row
            for row in results.fits
            if (row.world, row.base, row.setting) == ("noise", base.name, setting.name)
        )
        assert min(sums) == pytest.approx(sums[A_GRID.index(fit.a)], rel=1e-12)
        assert fit.at_bound == (fit.a in (A_GRID[0], A_GRID[-1]))


def test_the_scores_are_those_of_the_test_leagues_only() -> None:
    results = small()
    fits = {(row.world, row.base, row.setting): row.a for row in results.fits}
    numbers = range(SMALL.tuning, SMALL.tuning + SMALL.test)
    cases = (
        (NOISE, PLAYED, V1, SETTINGS[2]),
        (HONEST, OUTSIDERS, DEFAULTS, SETTINGS[1]),
        (HONEST, PLAYED, V1, SETTINGS[1]),
    )
    for simulated, place, base, setting in cases:
        (row,) = (
            row
            for row in results.scores
            if (row.world, row.place, row.base, row.setting)
            == (simulated.name, place, base.name, setting.name)
        )
        cfg = setting.change(base.cfg)
        leagues = [simulated.play(5, number, SMALL.nights) for number in numbers]

        def mean(
            a: float,
            night: Callable[[int], bool] = lambda night: True,
            *,
            leagues: list[SimulatedLeague] = leagues,
            cfg: Config = cfg,
            place: str = place,
        ) -> tuple[float, float]:
            each = [by_hand(league, cfg, a, place, night) for league in leagues]
            return statistics.fmean(b for b, _ in each), statistics.fmean(x for _, x in each)

        own = fits[simulated.name, base.name, setting.name]
        present = fits[simulated.name, base.name, "present"]
        published = {"v1": 0.476, "Config()": 1.0}[base.name]
        found = row.means
        assert (found.brier_own_a, found.log_loss_own_a) == pytest.approx(mean(own))
        assert (found.brier_present_a, found.log_loss_present_a) == pytest.approx(mean(present))
        assert found.brier_published_a == pytest.approx(mean(published)[0])
        assert found.brier_nights_1_to_8 == pytest.approx(mean(own, lambda n: n < 8)[0])
        assert found.brier_later_nights == pytest.approx(mean(own, lambda n: n >= 8)[0])
        settled = [m for x in leagues for m in x.moments if m.place == place and m.settled]
        early = [m for x in leagues for m in x.moments if m.place == place and not m.settled]
        assert (row.settled, row.early) == (len(settled), len(early))


def test_the_calibrations_do_not_change_with_the_test_leagues() -> None:
    more = run_study(PARTS[:1], 5, replace(SMALL, test=2), 1)
    assert more.fits == tuple(row for row in small().fits if row.part == "first")
    assert more.bests == tuple(row for row in small().bests if row.part == "first")


def test_every_setting_is_scored_on_the_same_matches() -> None:
    counts: dict[tuple[str, str], set[tuple[int, int, int]]] = {}
    for row in small().scores:
        counts.setdefault((row.world, row.place), set()).add((row.leagues, row.settled, row.early))
    assert counts.keys() == {
        ("noise", PLAYED),
        ("honest", PLAYED),
        ("honest", INSIDE),
        ("honest", OUTSIDERS),
    }
    assert all(len(found) == 1 for found in counts.values())


def test_the_comparisons_are_counted() -> None:
    # 3 settings in 1 place and 1 setting in 2 places, under 2 bases and 2 calibrations.
    assert comparisons_in(PARTS) == (3 * 1 + 1 * 2) * 2 * 2 == len(small().contrasts)
    assert small().compared == 20


def test_a_contrast_is_the_present_score_minus_that_of_the_setting() -> None:
    results = small()
    means = {(r.world, r.base, r.place, r.setting): r.means for r in results.scores}
    for row in results.contrasts:
        present = means[row.world, row.base, row.place, "present"].brier_own_a
        own = means[row.world, row.base, row.place, row.setting]
        value = own.brier_present_a if row.second else own.brier_own_a
        assert present is not None and value is not None
        assert row.interval.estimate == row.corrected.estimate
        assert row.interval.estimate == pytest.approx(present - value, abs=1e-12)
        assert row.corrected.low <= row.interval.low <= row.interval.high <= row.corrected.high
        assert row.verdict is verdict(row.corrected)


def test_the_verdict_is_that_of_the_corrected_interval_and_not_of_the_plain_one() -> None:
    part = Part("made up", (NOISE,), SETTINGS[:2], count_moments)
    present = Means(*[0.25] * 8)

    def league(gain: float) -> _Tested:
        """The other setting gains on the main measure, and loses as much on the second one."""
        other = replace(present, brier_own_a=0.25 - gain, brier_present_a=0.25 + gain)
        runs = ((present,), (other,)) * len(BASES)
        return _Tested((10,), (0,), runs, (EndError(0.0, None, None),) * len(runs), ())

    leagues = [league(gain) for gain in (0.002, 0.003, 0.003, 0.003, 0.004)]
    rows = _contrast(part, NOISE, leagues, 2544)
    plain = {False: Verdict.BETTER, True: Verdict.WORSE}
    assert [(row.base, row.second) for row in rows] == [
        (base.name, second) for base in BASES for second in plain
    ]
    for row in rows:
        assert verdict(row.interval) is plain[row.second]
        assert verdict(row.corrected) is Verdict.NOT_SETTLED
        assert row.verdict is Verdict.NOT_SETTLED


def test_the_second_measure_has_the_calibration_of_the_present_setting_of_its_base() -> None:
    fitted = {"v1": (0.5, 0.9, 1.3, 1.7), "Config()": (0.7, 1.1, 1.5, 1.9)}
    calibrations = tuple(a for base in BASES for a in fitted[base.name])
    task = _TestTask(HONEST, SETTINGS, 5, 0, 5, calibrations, count_moments)
    league = task.play()
    runs = iter(_test(task).means)
    for base in BASES:
        present = fitted[base.name][0]
        for setting in SETTINGS:
            found, _ = evidence(league, setting.change(base.cfg))
            for place, means in zip((PLAYED, INSIDE, OUTSIDERS), next(runs), strict=True):
                chances = [
                    calibrated(log_odds, present)
                    for m, log_odds in zip(league.moments, found, strict=True)
                    if m.settled and m.place == place and log_odds is not None
                ]
                expected = (
                    statistics.fmean((1 - chance) ** 2 for chance in chances),
                    statistics.fmean(-math.log(chance) for chance in chances),
                )
                assert (means.brier_present_a, means.log_loss_present_a) == pytest.approx(
                    expected, rel=1e-12
                )


def test_the_corrected_interval_is_as_wide_as_the_number_of_comparisons_asks() -> None:
    row = next(row for row in small().contrasts if row.setting == "lighter")
    plain, corrected = (x.high - x.estimate for x in (row.interval, row.corrected))
    expected = t_critical(0.05 / 20 / 2, 2) / t_critical(0.025, 2)
    assert corrected / plain == pytest.approx(expected)


def test_two_equal_settings_differ_by_exactly_nothing() -> None:
    rows = [row for row in small().contrasts if row.setting == "the same"]
    assert len(rows) == 12
    for row in rows:
        assert row.interval == row.corrected == Interval(0, 0, 0)
        assert row.verdict is Verdict.NO_MATERIAL_DIFFERENCE


def test_a_lower_weight_comes_out_ahead_when_the_reports_are_pure_noise() -> None:
    estimates = {
        row.setting: row.interval.estimate
        for row in small().contrasts
        if (row.world, row.base, row.second) == ("noise", "v1", False)
    }
    assert estimates["lighter"] > 0.001 > 0 > estimates["heavier"]


def test_the_best_setting_is_picked_on_the_tuning_leagues() -> None:
    results = small()
    for best in results.bests:
        assert best.settings == (4 if best.world == "noise" else 2)
    picked = {(row.world, row.base, row.place): row.setting for row in results.bests}
    assert len(picked) == len(results.bests) == 2 + 4
    assert picked["noise", "v1", PLAYED] == "lighter"
    # The first of equal settings.
    assert picked["honest", "v1", INSIDE] == "present"


def test_the_error_at_the_end_is_that_of_the_pool_and_of_the_group() -> None:
    results = small()
    rows = {(row.world, row.base, row.setting): row for row in results.errors}
    assert rows["noise", "v1", "present"].group is None
    assert rows["noise", "v1", "present"].offset is None
    found = rows["honest", "Config()", "present"]
    pools, groups, offsets = [], [], []
    for number in range(SMALL.tuning, SMALL.tuning + SMALL.test):
        league = HONEST.play(5, number, SMALL.nights)
        engine = RatingEngine(DEFAULTS.cfg)
        for m in league.moments:
            if m.entered:
                engine.record(m.entered)
        # Under Config() a rating is on the scale of true skill.
        gaps = {
            p: engine.state(p, RatingFormat.DOUBLES).rating - skill
            for p, skill in league.skill.items()
        }
        group = [gaps[p] for p in league.group]
        outside = [gap for p, gap in gaps.items() if p not in league.group]
        pools.append(statistics.pstdev(gaps.values()))
        groups.append(statistics.pstdev(group))
        offsets.append(abs(statistics.fmean(group) - statistics.fmean(outside)))
    expected = tuple(statistics.fmean(x) for x in (pools, groups, offsets))
    assert (found.pool, found.group, found.offset) == pytest.approx(expected)


def test_a_look_at_each_test_league_is_kept_in_order() -> None:
    looks = small().looks["first", "noise"]
    numbers = range(SMALL.tuning, SMALL.tuning + SMALL.test)
    assert looks == tuple(count_moments(NOISE.play(5, n, SMALL.nights)) for n in numbers)


def test_the_number_of_jobs_changes_nothing() -> None:
    assert run_study(PARTS, 5, SMALL, 2) == small()


def test_another_seed_gives_other_numbers() -> None:
    assert run_study(PARTS[1:], 6, SMALL, 1).scores != small().scores[-12:]


@pytest.mark.parametrize("sizes", [(0, 3, 3), (1, 1, 3), (1, 2, 0)])
def test_sizes_that_give_no_interval_are_refused(sizes: tuple[int, int, int]) -> None:
    with pytest.raises(ValueError):
        StudySizes(*sizes)


def test_a_season_without_a_settled_match_is_refused() -> None:
    with pytest.raises(ValueError, match="no settled match"):
        run_study(PARTS[:1], 5, replace(SMALL, nights=1), 1)
