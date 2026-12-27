# SPDX-License-Identifier: AGPL-3.0-or-later
"""The design of the study as the plan fixes it, and its rates, means and rules.

The checks work every rate and mean out again from the rows, in a simpler way.
"""

import math
import statistics
from collections.abc import Callable
from pathlib import Path

import pytest
from small_team_weight import (
    FEW_WEIGHTS,
    FEW_WORLDS,
    SMALL_SEED,
    SMALL_SIZES,
    Case,
    made_up,
    no_fit,
    only_offers,
    small_team_weight,
    with_fit,
)

from open_evaluation import weight_fit
from open_evaluation.intervals import Interval
from open_evaluation.predict import rate
from open_evaluation.simulations import weight_study as study
from open_evaluation.simulations.rating import V1
from open_evaluation.simulations.weight_leagues import BASE, TRUE_WEIGHTS, WORLDS, grow, seed_of
from open_evaluation.simulations.weight_study import (
    Coverage,
    Decider,
    Finding,
    Kind,
    Lean,
    Rate,
    Sizes,
    WeightResults,
    bias_rows,
    coverage_rows,
    failing_cells,
    finding_rows,
    halves,
    lasting_bias,
    no_fit_rows,
    offer_rows,
    read_coverage,
    read_lean,
    repeated_rows,
    run_team_weight,
    stretch_rows,
)

MATCHES = (400, 800, 1600, 3200, 6400)


# The design


def test_the_design_is_that_of_the_plan() -> None:
    # The seed is spelled backwards, so that no test holds it.
    assert str(study.SEED)[::-1] == "92216202"
    assert study.NAME == "team-weight"
    assert study.SIZES == Sizes(leagues=200, matches=MATCHES)
    assert BASE is V1
    assert (study.FALSE_ALARM_BAR, study.BIAS_BAR, study.COVERED) == (0.05, 0.02, 0.95)
    assert (study.FOUND_BAR, study.MISSED_BAR, study.ENOUGH_WORLDS) == (0.8, 0.5, 5)
    assert study.LEAST_VALUES == 20
    with pytest.raises(ValueError):
        Sizes(leagues=1)
    with pytest.raises(ValueError):
        Sizes(matches=(20, 10))


def test_no_test_names_the_seed_of_the_study() -> None:
    files = list(Path(__file__).parents[1].rglob("*.py"))
    assert Path(__file__) in files
    seed = str(study.SEED)
    assert not [path.name for path in files if seed in path.read_text().replace("_", "")]


# A tiny run


def test_a_run_has_a_row_for_each_league_and_size() -> None:
    results = small_team_weight()
    assert [(one.world, one.weight, one.league, one.size) for one in results.looks] == [
        (world.name, weight, league, size)
        for world in FEW_WORLDS
        for weight in FEW_WEIGHTS
        for league in (0, 1)
        for size in (12, 30)
    ]


def test_each_row_holds_the_fit_of_the_command_on_its_own_ledger() -> None:
    results = small_team_weight()
    for world in FEW_WORLDS:
        for weight, w in FEW_WEIGHTS.items():
            grown = grow(seed_of(SMALL_SEED, world.name, weight, 1), world, w, (12, 30))
            for size, one in zip((12, 30), grown, strict=True):
                (look,) = [
                    look
                    for look in results.looks
                    if (look.world, look.weight, look.league, look.size)
                    == (world.name, weight, 1, size)
                ]
                assert look.found == weight_fit.fit_weight(one.matches, V1.cfg)
                assert look.found.matches == size
                ratings = rate(one.matches, V1.cfg, one.matches[-1].played_on)["doubles"]
                order = sorted(one.skill, key=one.skill.get)
                for half, slope in ((order[:12], look.weaker), (order[12:], look.stronger)):
                    skill = [one.skill[p] for p in half]
                    nominal = [3.5 + 2.9 * (ratings.get(p, 3.5) - 3.5) for p in half]
                    expected = statistics.covariance(skill, nominal) / statistics.variance(skill)
                    assert slope == pytest.approx(expected, abs=1e-9)


def test_another_rule_of_the_command_changes_the_study(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = []

    def always(matches: int, grid: object, interval: Interval | None) -> tuple[float, None]:
        asked.append(interval)
        return 0.77, None

    monkeypatch.setattr(weight_fit, "verdict", always)
    found = run_team_weight(SMALL_SEED, SMALL_SIZES, 1, FEW_WORLDS[:1], {"2/3": FEW_WEIGHTS["2/3"]})
    assert {(look.found.offered, look.offered_by_date) for look in found.looks} == {(0.77, 0.77)}
    # The fit asks with the two-way interval, and the study then with that of the dates.
    looks = [
        interval for look in found.looks for interval in (look.found.two_way, look.found.by_date)
    ]
    assert asked == looks and any(looks)


@pytest.mark.parametrize(
    "found, expected",
    [
        (with_fit(Case("", "2/3", 400, 0), 0.62, (0.4, 0.8), (0.51, 0.7)), 0.62),
        (with_fit(Case("", "2/3", 400, 0), 0.62, (0.51, 0.7), (0.4, 0.8)), None),
        (with_fit(Case("", "2/3", 399, 0), 0.62, (0.51, 0.7), (0.51, 0.7)), None),
        (no_fit(Case("", "2/3", 400, 0)), None),
        (no_fit(Case("", "2/3", 400, 0), "flat"), None),
    ],
)
def test_the_date_interval_goes_through_the_same_rule(
    found: weight_fit.WeightFit, expected: float | None
) -> None:
    assert study.offer_by_date(found) == expected


def test_the_halves_are_split_by_true_skill() -> None:
    skill = {"a": 5.0, "b": 2.0, "c": 4.0, "d": 3.0}
    ratings = {"a": 4.4, "b": 3.0, "c": 4.0, "d": 3.7}
    assert halves(ratings, skill) == pytest.approx((0.7, 0.4))


# Rates


def test_a_rate_has_the_wilson_interval_of_the_plan() -> None:
    assert Rate(17, 200).interval.low == pytest.approx(0.0537, abs=1e-4)
    assert Rate(16, 200).interval.low < 0.05
    for count, of in ((0, 200), (3, 40), (200, 200)):
        interval, share = Rate(count, of).interval, count / of
        # Both ends solve (share - p)^2 = z^2 p (1 - p) / n.
        for end in (interval.low, interval.high):
            z = 1.959963984540054
            assert (share - end) ** 2 == pytest.approx(z**2 * end * (1 - end) / of, abs=1e-12)
        assert interval.low <= share <= interval.high
    assert Rate(0, 200).interval.low == 0 and Rate(200, 200).interval.high == 1
    assert Rate(0, 0).interval is None and Rate(0, 0).share is None


def rows_where(results: WeightResults, world: str, weight: str, size: int) -> list[study.Look]:
    return [
        look
        for look in results.looks
        if (look.world, look.weight, look.size) == (world, weight, size)
    ]


def cells() -> list[tuple[str, str, int]]:
    return [
        (world.name, weight, size)
        for world in WORLDS
        for weight in TRUE_WEIGHTS
        for size in MATCHES
    ]


def test_the_offers_of_each_cell_are_counted_over_all_its_leagues() -> None:
    results = made_up()
    found = {
        (row.world, row.weight, row.size, row.decider): row.rate for row in offer_rows(results)
    }
    assert len(found) == 105 * 2
    counts = set()
    without = 0
    for cell in cells():
        rows = rows_where(results, *cell)
        two_way = sum(look.found.reason is None for look in rows)
        by_date = sum(
            look.found.by_date is not None and look.found.by_date.low > 0.5 for look in rows
        )
        assert found[(*cell, Decider.TWO_WAY)] == Rate(two_way, 40)
        assert found[(*cell, Decider.DATE)] == Rate(by_date, 40)
        counts |= {two_way, by_date}
        without += sum(look.found.fit is None for look in rows)
    assert len(counts) > 15 and without > 90


def test_repeated_looks_count_a_league_with_an_offer_at_any_size() -> None:
    results = made_up()
    found = {(row.world, row.decider): row for row in repeated_rows(results)}
    assert len(found) == 7 * 2
    differ = 0
    for world in WORLDS:
        for decider in Decider:
            leagues = {
                look.league
                for look in results.looks
                if (look.world, look.weight) == (world.name, "0.50")
                and (
                    look.found.offered is not None
                    if decider is Decider.TWO_WAY
                    else look.offered_by_date is not None
                )
            }
            row = found[world.name, decider]
            assert row.rate == Rate(len(leagues), 40)
            assert (row.weight, row.size) == ("0.50", None)
            last = rows_where(results, world.name, "0.50", 6400)
            differ += len(leagues) != sum(look.found.offered is not None for look in last)
    assert differ > 6


# The bar for false alarms


def failing(count: int, *, weight: str = "0.50") -> list[tuple[str, int]]:
    """The cells that fail when one cell has so many offers."""
    results = only_offers(
        lambda case: (
            case.weight == weight
            and (case.world, case.size) == ("skewed skills", 1600)
            and case.league < count
        )
    )
    return [(row.world, row.size) for row in failing_cells(results)]


def test_the_bar_fails_from_17_false_alarms_in_200_leagues() -> None:
    assert failing(16) == []
    assert failing(17) == [("skewed skills", 1600)]


def test_the_bar_reads_only_the_leagues_with_nothing_to_find() -> None:
    assert failing(200, weight="0.58") == failing(200, weight="2/3") == []


def test_the_bar_reads_every_cell_with_the_two_way_interval() -> None:
    assert len(failing_cells(only_offers(lambda case: True))) == 35
    narrow = made_up(lambda case: with_fit(case, 0.55, (0.4, 0.7), (0.52, 0.6)), leagues=30)
    assert failing_cells(narrow) == []


# Finding a weight that is there


def finding(share: float, worlds: int) -> Finding:
    """The reading for 0.58 at 800 matches with this rate in some worlds, and 65% in the others."""
    names = [world.name for world in WORLDS[:worlds]]

    def offers(case: Case) -> bool:
        return case.league < 200 * (share if case.world in names else 0.65)

    (row,) = [
        row for row in finding_rows(only_offers(offers)) if (row.weight, row.size) == ("0.58", 800)
    ]
    return row.finding


@pytest.mark.parametrize(
    "share, worlds, expected",
    [
        (0.9, 5, Finding.FOUND),
        (0.9, 4, Finding.NEITHER),
        (0.82, 7, Finding.NEITHER),  # above 80%, but not its interval
        (0.4, 5, Finding.MISSED),
        (0.4, 4, Finding.NEITHER),
        (0.47, 7, Finding.NEITHER),
        (0.65, 7, Finding.NEITHER),
        (0.7, 7, Finding.NEITHER),
    ],
)
def test_a_weight_is_found_or_missed_in_five_worlds(
    share: float, worlds: int, expected: Finding
) -> None:
    assert finding(share, worlds) is expected


def test_the_findings_are_of_each_weight_that_is_there_and_size() -> None:
    def offers(case: Case) -> bool:
        return case.size >= (3200 if case.weight == "0.58" else 800)

    rows = finding_rows(only_offers(offers, leagues=60))
    assert [(row.weight, row.size, row.above, row.below) for row in rows] == [
        (weight, size, 7 if size >= least else 0, 0 if size >= least else 7)
        for weight, least in (("0.58", 3200), ("2/3", 800))
        for size in MATCHES
    ]


# Bias


def test_the_bias_is_the_mean_of_the_fits_and_of_the_offered_values_apart() -> None:
    results = made_up()
    rows = {(row.world, row.weight, row.size, row.kind): row for row in bias_rows(results)}
    assert len(rows) == 105 * 2
    means = set()
    for cell in cells():
        truth = {"0.50": 0.5, "0.58": 0.58, "2/3": 2 / 3}[cell[1]]
        looks = rows_where(results, *cell)
        fits = [look.found.fit for look in looks if look.found.fit is not None]
        offered = [look.found.offered for look in looks if look.found.offered is not None]
        for kind, values in ((Kind.FITS, fits), (Kind.OFFERED, offered)):
            row = rows[(*cell, kind)]
            assert row.leagues == len(values)
            if not values:
                assert row.mean is row.interval is row.sd is None
                continue
            mean = sum(values) / len(values) - truth
            assert row.mean == pytest.approx(mean, abs=1e-12)
            means.add(round(row.mean, 3))
            if len(values) < 2:
                assert row.interval is row.sd is None
                continue
            sd = math.sqrt(sum((v - truth - mean) ** 2 for v in values) / (len(values) - 1))
            assert row.sd == pytest.approx(sd, abs=1e-12)
            if len(values) == 40:
                # The t value for 39 degrees of freedom, from a printed table.
                half = 2.0227 * sd / math.sqrt(40)
                assert row.interval.high - mean == pytest.approx(half, abs=1e-5)
    assert len(means) > 60


@pytest.mark.parametrize(
    "low, high, expected",
    [
        (0.021, 0.04, Lean.HIGH),
        (0.02, 0.04, Lean.NOT_SETTLED),
        (0.001, 0.04, Lean.NOT_SETTLED),
        (-0.04, -0.021, Lean.LOW),
        (-0.04, -0.02, Lean.NOT_SETTLED),
        (-0.02, 0.02, Lean.SMALL),
        (0.001, 0.019, Lean.SMALL),
        (-0.021, 0.01, Lean.NOT_SETTLED),
    ],
)
def test_the_reading_of_a_bias(low: float, high: float, expected: Lean) -> None:
    assert read_lean(Interval((low + high) / 2, low, high), 20) is expected


def test_a_bias_without_enough_values_is_not_settled() -> None:
    assert read_lean(None, 1) is Lean.NOT_SETTLED
    # Two equal offers have an interval without width.
    equal = Interval(0.08, 0.08, 0.08)
    assert [read_lean(equal, count) for count in (2, 19, 20)] == [
        Lean.NOT_SETTLED,
        Lean.NOT_SETTLED,
        Lean.HIGH,
    ]


def test_the_readings_of_the_rows_count_their_own_values() -> None:
    results = only_offers(lambda case: case.league < (19 if case.size == 400 else 20))
    leans = {
        (row.size, row.lean)
        for row in bias_rows(results)
        if row.kind is Kind.OFFERED and row.weight == "0.50"
    }
    assert {lean for size, lean in leans if size == 400} == {Lean.NOT_SETTLED}
    assert {lean for size, lean in leans if size > 400} == {Lean.SMALL}


def test_only_the_fits_can_have_a_lasting_bias() -> None:
    results = made_up()
    expected = [
        (row.world, row.weight)
        for row in bias_rows(results)
        if row.size == 6400 and row.kind is Kind.FITS and row.lean in (Lean.HIGH, Lean.LOW)
    ]
    assert [(row.world, row.weight) for row in lasting_bias(results)] == expected
    assert 3 < len(expected) < 21
    assert {row.kind for row in lasting_bias(results)} == {Kind.FITS}


# Coverage


def test_the_coverage_is_among_the_leagues_that_have_an_interval() -> None:
    results = made_up()
    rows = {(row.world, row.weight, row.size, row.decider): row for row in coverage_rows(results)}
    assert len(rows) == 105 * 2
    seen = set()
    for cell in cells():
        truth = {"0.50": 0.5, "0.58": 0.58, "2/3": 2 / 3}[cell[1]]
        found = [look.found for look in rows_where(results, *cell)]
        for decider, intervals in (
            (Decider.TWO_WAY, [one.two_way for one in found if one.two_way is not None]),
            (Decider.DATE, [one.by_date for one in found if one.by_date is not None]),
        ):
            inside = [one for one in intervals if not (one.low > truth or one.high < truth)]
            row = rows[(*cell, decider)]
            assert row.rate == Rate(len(inside), len(intervals))
            assert row.coverage is read_coverage(row.rate)
            seen.add(row.rate)
    assert len(seen) > 40


@pytest.mark.parametrize(
    "covered, of, expected",
    [
        (181, 200, Coverage.LESS),
        (184, 200, Coverage.UNCLEAR),
        (190, 200, Coverage.UNCLEAR),
        (196, 200, Coverage.UNCLEAR),
        (198, 200, Coverage.MORE),
        (0, 0, Coverage.UNCLEAR),
    ],
)
def test_the_reading_of_a_coverage(covered: int, of: int, expected: Coverage) -> None:
    assert read_coverage(Rate(covered, of)) is expected


# The leagues without a fit, and the stretch


def test_the_leagues_without_a_fit_are_counted_by_reason() -> None:
    results = made_up()
    rows = no_fit_rows(results)
    assert [(row.world, row.weight, row.size) for row in rows] == cells()
    for row in rows:
        looks = rows_where(results, row.world, row.weight, row.size)
        reasons = [look.found.reason for look in looks if look.found.fit is None]
        assert row.leagues == 40
        assert row.without == len(reasons)
        assert dict(row.reasons) == {
            "too_few_matches": 0,
            "flat": reasons.count("flat"),
            "grid_end": reasons.count("grid_end"),
        }
    assert any(dict(row.reasons)["flat"] for row in rows)


def test_the_stretch_is_the_mean_slope_of_each_half() -> None:
    results = made_up()
    rows = {(row.world, row.weight, row.size, row.half): row for row in stretch_rows(results)}
    assert len(rows) == 105 * 2
    for cell in cells():
        looks = rows_where(results, *cell)
        for half, slopes in (
            ("weaker", [look.weaker for look in looks]),
            ("stronger", [look.stronger for look in looks]),
        ):
            row = rows[(*cell, half)]
            assert row.leagues == 40
            assert row.interval.estimate == pytest.approx(sum(slopes) / 40, abs=1e-12)
            assert row.interval.low < row.interval.estimate < row.interval.high


def all_flat(case: Case) -> weight_fit.WeightFit:
    return no_fit(case, "flat")


@pytest.mark.parametrize("find", [all_flat, no_fit])
def test_a_study_without_any_fit_has_rates_of_0_and_no_means(
    find: Callable[[Case], weight_fit.WeightFit],
) -> None:
    results = made_up(find, leagues=3)
    assert {row.rate for row in offer_rows(results)} == {Rate(0, 3)}
    assert {(row.leagues, row.mean, row.lean) for row in bias_rows(results)} == {
        (0, None, Lean.NOT_SETTLED)
    }
    assert {(row.rate, row.coverage) for row in coverage_rows(results)} == {
        (Rate(0, 0), Coverage.UNCLEAR)
    }
    assert {row.without for row in no_fit_rows(results)} == {3}
