# SPDX-License-Identifier: AGPL-3.0-or-later
import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date

import pytest
from open_engine import Config, Match, RatingFormat

from conftest import engine_match, match_id
from few_matches import brier, few_cycle
from open_evaluation import baselines, rows
from open_evaluation.baselines import DEFAULT_ELO, EloSettings, FittedBaseline, Settings
from open_evaluation.cycle_data import CycleData
from open_evaluation.eligibility import Group
from open_evaluation.engine_run import Prediction
from open_evaluation.glicko2 import DEFAULT_GLICKO2
from open_evaluation.intervals import date_interval, two_way_interval
from open_evaluation.rows import Row, build_table, by_date, compare_candidate, estimate
from open_evaluation.trueskill import DEFAULT_TRUESKILL
from score_data import LOCK, RELEASE, cycle_of, small_ledger, wide_ledger

FEW = 20  # resamples
SCORED = (7, 8, 9, 10, 12, 13)
NAMES = [
    "Locked release",
    "Engine defaults",
    "Elo, tuned and calibrated",
    "Elo, tuned, uncalibrated",
    "Elo, default",
    "Glicko-2, tuned and calibrated",
    "Glicko-2, tuned, uncalibrated",
    "Glicko-2, default",
    "TrueSkill, tuned and calibrated",
    "TrueSkill, tuned, uncalibrated",
    "TrueSkill, default",
    "Higher-rated team wins",
    "Coin flip",
]


@dataclass(frozen=True)
class Played:
    match_id: str
    played_on: date
    players: tuple[str, ...]


def predictions(values: Mapping[int, tuple[float, float]]) -> dict[str, Prediction]:
    """Predictions by match number, each an expected share and a win probability."""
    return {
        match_id(number): Prediction(match_id(number), share, chance)
        for number, (share, chance) in values.items()
    }


@pytest.fixture
def data() -> CycleData:
    """Team A wins every scored match but match 12.

    The locked release gives team A 0.8 in every match, and 0.6 in match 12. The
    scores are 11-5 four times, then 5-11 and 11-9.
    """
    locked = {number: (0.6, 0.6 if number == 12 else 0.8) for number in SCORED}
    default = dict.fromkeys(SCORED, (0.5, 0.5))
    return replace(
        cycle_of(small_ledger()), locked=predictions(locked), default=predictions(default)
    )


def by_name(data: CycleData) -> dict[str, Row]:
    return {row.name: row for row in build_table(data, FEW).rows}


def values_of(row: Row) -> dict[str, float | None]:
    return {name: found.value for name, found in row.metrics.items()}


def differences_of(row: Row) -> dict[str, float | None]:
    return {name: found.value for name, found in row.differences.items()}


def test_the_rows_are_those_of_the_method_in_its_order(data: CycleData) -> None:
    table = build_table(data, FEW)
    assert [row.name for row in table.rows] == NAMES
    assert table.common == data.scored
    assert list(table.tuned) == ["Elo", "Glicko-2", "TrueSkill"]


def test_the_locked_release_by_hand(data: CycleData) -> None:
    row = by_name(data)["Locked release"]
    assert values_of(row) == pytest.approx(
        {
            "brier": (5 * 0.2**2 + 0.6**2) / 6,
            "log_loss": -(5 * math.log(0.8) + math.log(0.4)) / 6,
            "accuracy": 5 / 6,
            # The actual shares are 0.6875 four times, then 0.3125 and 0.55.
            "share_mse": (4 * 0.0875**2 + 0.2875**2 + 0.05**2) / 6,
            "share_mae": (4 * 0.0875 + 0.2875 + 0.05) / 6,
            "favourite_bias": (4 * 0.0875 - 0.2875 - 0.05) / 6,
        }
    )
    assert (row.settings, row.differences) == (RELEASE.parameter_set, {})


def test_the_simple_rows_by_hand(data: CycleData) -> None:
    rows = by_name(data)
    locked = 0.56 / 6
    hard, coin = rows["Higher-rated team wins"], rows["Coin flip"]
    # The locked release expects more than half of the points for team A in every match.
    assert values_of(hard) == pytest.approx({"brier": 1 / 6, "accuracy": 5 / 6})
    assert differences_of(hard) == pytest.approx({"brier": 1 / 6 - locked, "accuracy": 0})
    assert values_of(coin) == pytest.approx(
        {"brier": 0.25, "log_loss": math.log(2), "accuracy": 0.5}
    )
    # Row minus locked release: a positive Brier difference means the release did better.
    assert differences_of(coin)["brier"] == pytest.approx(0.25 - locked)
    assert differences_of(coin)["accuracy"] == pytest.approx(0.5 - 5 / 6)
    assert coin.differences["brier"].matches == 6


def test_only_the_engine_rows_have_a_point_share() -> None:
    data = cycle_of(wide_ledger())
    numbers = [100 * group + number for group in range(4) for number in SCORED]
    data = replace(data, default=predictions(dict.fromkeys(numbers, (0.5, 0.5))))
    with_share = [name for name, row in by_name(data).items() if "share_mse" in row.metrics]
    assert with_share == NAMES[:2]
    default = by_name(data)["Engine defaults"]
    assert default.metrics["share_mae"].value == pytest.approx((5 * 0.1875 + 0.05) / 6)
    assert default.settings == "Config()"
    assert set(default.differences) == {"brier", "log_loss", "accuracy"}


def test_the_default_elo_row_by_hand(data: CycleData) -> None:
    # Players 1 and 2 win matches 1 to 11, the declined match 11 too. K 32 moves each
    # player by 32 (1 - p), so the gap between the teams grows by twice that.
    gap, chances = 0.0, {}
    for number in range(1, 12):
        chances[number] = 1 / (1 + 10 ** (-gap / 400))
        gap += 64 * (1 - chances[number])
    # Then each team has one stronger and one weaker player, moved by the same amount.
    chances |= {12: 0.5, 13: 0.5}
    errors = [(1 - chances[number]) ** 2 for number in SCORED]
    row = by_name(data)["Elo, default"]
    assert row.metrics["brier"].value == pytest.approx(math.fsum(errors) / 6)
    assert row.settings == "K 32"


def test_a_short_history_gives_the_defaults_and_says_why(data: CycleData) -> None:
    rows = by_name(data)
    assert rows["Elo, tuned and calibrated"].settings == "K 32, a 1.00"
    assert rows["Elo, tuned, uncalibrated"].settings == "K 32"
    assert rows["Glicko-2, default"].settings == "tau 0.5, RD 350, 7-day period"
    assert rows["TrueSkill, default"].settings == "beta 4.167, tau 0.08333"
    for system in ("Elo", "Glicko-2", "TrueSkill"):
        default = values_of(rows[f"{system}, default"])
        for name in (f"{system}, tuned and calibrated", f"{system}, tuned, uncalibrated"):
            assert values_of(rows[name]) == pytest.approx(default)
            assert rows[name].note == (
                "The history holds 1 of the 400 eligible matches that tuning needs, "
                "so the defaults are used."
            )
        assert rows[f"{system}, default"].note == ""


def test_every_row_is_scored_on_the_matches_that_all_rows_predict(data: CycleData) -> None:
    fewer = {key: one for key, one in data.default.items() if key != match_id(12)}
    table = build_table(replace(data, default=fewer), FEW)
    # The defaults get counts only, so they take no match out.
    assert [match.match_id for match in table.common] == [match_id(number) for number in SCORED]
    for row in table.rows:
        found = (*row.metrics.values(), *row.differences.values())
        assert {one.matches for one in found} == {5 if row.name == "Engine defaults" else 6}
    assert values_of(table.rows[0])["brier"] == pytest.approx((5 * 0.04 + 0.36) / 6)
    # From twenty declined matches on, the defaults have numbers, and every row loses them.
    data = few_cycle(45, default=range(20))
    table = build_table(data, FEW)
    kept = [match for match in data.scored if match.match_id in data.default]
    assert len(kept) == 25 and list(table.common) == kept
    counts = {
        found.matches
        for row in table.rows
        for found in (*row.metrics.values(), *row.differences.values())
    }
    assert counts == {25}
    chances = [(match, data.locked[match.match_id].win_probability) for match in kept]
    expected = sum(brier(match, chance) for match, chance in chances) / 25
    assert values_of(table.rows[0])["brier"] == pytest.approx(expected)


def fitted(settings: Settings, a: float) -> FittedBaseline[Settings]:
    return FittedBaseline(settings, a=a, tuned=True)


@pytest.mark.parametrize(
    ("a", "note"),
    [
        (0.20, "The fitted a is at its bound, 0.20."),
        (3.00, "The fitted a is at its bound, 3.00."),
        (0.85, ""),
    ],
)
def test_a_calibration_at_its_bound_is_named(
    a: float, note: str, data: CycleData, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rows, "fit", lambda history, cfg, grid, default, group: fitted(default, a))
    found = by_name(data)
    assert found["Elo, tuned and calibrated"].note == note
    assert found["Elo, tuned and calibrated"].settings == f"K 32, a {a:.2f}"
    # The bound says nothing about the row that does not use a.
    assert found["Elo, tuned, uncalibrated"].note == ""


def test_the_tuned_rows_use_the_fitted_setting_and_calibration(
    data: CycleData, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake(
        history: Sequence[Match],
        cfg: Config,
        grid: Sequence[Settings],
        default: Settings,
        group: Group,
    ) -> FittedBaseline[Settings]:
        return fitted(EloSettings(100) if default == DEFAULT_ELO else default, 0.5)

    monkeypatch.setattr(rows, "fit", fake)
    table = build_table(data, FEW)
    elo = table.tuned["Elo"]
    assert elo.fitted.settings == EloSettings(100)
    # The first match is even. Then each winner has 50 points more and each loser 50 less.
    chance = 1 / (1 + 10 ** (-100 / 400))
    assert elo.uncalibrated[match_id(2)] == pytest.approx(chance)
    assert elo.calibrated[match_id(2)] == pytest.approx(
        1 / (1 + math.exp(-0.5 * math.log(chance / (1 - chance))))
    )
    found = {row.name: row for row in table.rows}
    calibrated = [(1 - elo.calibrated[match_id(n)]) ** 2 if n != 12 else 0.25 for n in SCORED]
    assert found["Elo, tuned and calibrated"].metrics["brier"].value == pytest.approx(
        math.fsum(calibrated) / 6
    )
    assert found["Elo, tuned, uncalibrated"].settings == "K 100"


def test_no_baseline_runs_over_the_ledger_twice(
    data: CycleData, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[Settings] = []
    real = rows.probabilities

    def spy(
        ledger: Sequence[Match], settings: Settings, formats: Collection[RatingFormat]
    ) -> dict[str, float]:
        ran.append(settings)
        return real(ledger, settings, formats)

    monkeypatch.setattr(rows, "probabilities", spy)
    build_table(data, FEW)
    assert ran == [DEFAULT_ELO, DEFAULT_GLICKO2, DEFAULT_TRUESKILL]


def tuned_settings(ledger: list[Match]) -> dict[str, FittedBaseline[Settings]]:
    return {name: one.fitted for name, one in build_table(cycle_of(ledger), FEW).tuned.items()}


def test_a_match_after_the_lock_date_cannot_change_the_tuning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(baselines, "MIN_TUNING_MATCHES", 10)
    teams = [((1, 2), (3, 4)), ((1, 3), (2, 4)), ((1, 4), (2, 3))]
    # Two matches a day. Days 0 to 10 are the history, and the lock date is day 10.
    ledger = [
        engine_match(
            number + 1,
            day=number // 2,
            a=teams[number % 3][0],
            b=teams[number % 3][1],
            games=((11, 5),) if number % 4 else ((6, 11),),
        )
        for number in range(30)
    ]

    def flipped(*numbers: int) -> list[Match]:
        return [
            replace(match, games=tuple((b, a) for a, b in match.games))
            if index in numbers
            else match
            for index, match in enumerate(ledger, start=1)
        ]

    before = tuned_settings(ledger)
    assert all(one.tuned for one in before.values())
    # Matches 21 and 22 are on the lock date.
    assert ledger[21].played_on == LOCK
    assert tuned_settings(flipped(23)) == tuned_settings(flipped(*range(23, 31))) == before
    assert tuned_settings(flipped(22)) != before


def test_the_tuning_reads_the_history_through_the_lock_date(
    data: CycleData, monkeypatch: pytest.MonkeyPatch
) -> None:
    on_lock_date = engine_match(20, day=10)
    read: list[list[str]] = []

    def spy(
        history: Sequence[Match],
        cfg: Config,
        grid: Sequence[Settings],
        default: Settings,
        group: Group,
    ) -> FittedBaseline[Settings]:
        read.append([match.match_id for match in history])
        return fitted(default, 1.0)

    monkeypatch.setattr(rows, "fit", spy)
    build_table(cycle_of([*small_ledger(), on_lock_date]), FEW)
    assert read == [[match_id(number) for number in (1, 2, 3, 4, 5, 6, 20)]] * 3


def on_dates(dates: int) -> tuple[list[Match], list[float], list[Played]]:
    """One match on each date, each with its value, and the matches as an interval reads them."""
    matches = [
        engine_match(number, day=number, b=(3, 4 + number % 7)) for number in range(1, dates + 1)
    ]
    played = [Played(m.match_id, m.played_on, m.team_a + m.team_b) for m in matches]
    return matches, [number * 7 % 10 / 10 for number in range(1, dates + 1)], played


@pytest.mark.parametrize("dates", [30, 31])
def test_an_estimate_on_30_dates_has_both_intervals(dates: int) -> None:
    matches, values, played = on_dates(dates)
    found = estimate(matches, values, FEW)
    assert (found.matches, found.value) == (dates, pytest.approx(sum(values) / dates))
    assert found.two_way == two_way_interval(played, values, FEW)
    assert found.by_date == date_interval(played, values, FEW)
    assert by_date(matches, values, FEW) == found.by_date
    assert estimate(matches, values, FEW, private=True) == found


@pytest.mark.parametrize("dates", [4, 29])
def test_only_a_private_estimate_has_intervals_on_fewer_dates(dates: int) -> None:
    matches, values, played = on_dates(dates)
    found = estimate(matches, values, FEW)
    assert (found.matches, found.value) == (dates, pytest.approx(sum(values) / dates))
    assert (found.two_way, found.by_date) == (None, None)
    assert by_date(matches, values, FEW) is None
    private = estimate(matches, values, FEW, private=True)
    assert (private.matches, private.value) == (found.matches, found.value)
    assert private.two_way == two_way_interval(played, values, FEW)
    assert private.by_date == date_interval(played, values, FEW)
    assert by_date(matches, values, FEW, private=True) == private.by_date


def test_the_number_of_dates_counts_and_not_that_of_the_matches() -> None:
    matches = [engine_match(number, day=number % 29) for number in range(1, 200)]
    assert estimate(matches, [0.5] * 199, FEW).two_way is None


def test_matches_on_one_date_have_a_value_and_no_interval() -> None:
    matches = [engine_match(1), engine_match(2)]
    found = estimate(matches, [0.25, 0.75], FEW)
    assert (found.matches, found.value, found.two_way, found.by_date) == (2, 0.5, None, None)


def test_matches_on_three_dates_have_a_value_and_no_interval() -> None:
    values = [0.1, 0.5, 0.3, 0.9, 0.2, 0.4]
    for other in (4, 5):  # the same four players in every match, and one who changes
        matches = [
            engine_match(number, day=number % 3, b=(3, other + number * (other - 4)))
            for number in range(1, 7)
        ]
        found = estimate(matches, values, FEW)
        assert (found.value, found.two_way, found.by_date) == (pytest.approx(0.4), None, None)
        assert by_date(matches, values, FEW) is None
        private = estimate(matches, values, FEW, private=True)
        assert (private.two_way, private.by_date) == (None, None)
        assert by_date(matches, values, FEW, private=True) is None


def test_no_match_has_no_value() -> None:
    found = estimate([], [], FEW)
    assert (found.matches, found.value, found.two_way, found.by_date) == (0, None, None, None)


@pytest.mark.parametrize(("ledger", "scored"), [([], 0), (small_ledger()[:7], 1)])
def test_a_window_with_almost_nothing_still_has_every_row(ledger: list[Match], scored: int) -> None:
    data = cycle_of(ledger)
    table = build_table(data, FEW)
    assert [row.name for row in table.rows] == NAMES
    assert {found.matches for row in table.rows for found in row.metrics.values()} == {scored}
    assert all(found.two_way is None for row in table.rows for found in row.metrics.values())
    comparison = compare_candidate(replace(data, candidate=data.locked), FEW)
    assert comparison.differences["brier"].matches == scored


def test_a_candidate_is_compared_on_the_matches_that_both_sides_predict(data: CycleData) -> None:
    # It declines match 13 and predicts match 11, which the locked release declined.
    candidate = {number: (0.7, 0.9) for number in (7, 8, 9, 10, 11)} | {12: (0.4, 0.5)}
    found = compare_candidate(replace(data, candidate=predictions(candidate)), FEW)
    assert [match.match_id for match in found.common] == [
        match_id(number) for number in (7, 8, 9, 10, 12)
    ]
    assert (found.candidate_declined, found.locked_declined) == (1, 1)
    locked, other = (4 * 0.04 + 0.36) / 5, (4 * 0.01 + 0.25) / 5
    assert found.locked["brier"].value == pytest.approx(locked)
    assert found.candidate["brier"].value == pytest.approx(other)
    # Locked minus candidate: positive favours the candidate, as the criteria read it.
    assert found.differences["brier"].value == pytest.approx(locked - other)
    assert found.differences["log_loss"].value == pytest.approx(
        (-4 * math.log(0.8) - math.log(0.4) + 4 * math.log(0.9) + math.log(0.5)) / 5
    )
    assert set(found.differences) == {"brier", "log_loss"}
    assert found.candidate["share_mae"].value == pytest.approx((4 * 0.0125 + 0.0875) / 5)
    # The matches are on 5 dates: enough to decide, and too few to show what decided.
    assert found.differences["brier"].two_way is None
    assert found.ends_hidden
    assert found.deciding["brier"].estimate == pytest.approx(locked - other)
    assert set(found.deciding) == {"brier", "log_loss"}


def test_a_report_never_has_the_deciding_intervals(data: CycleData) -> None:
    found = compare_candidate(replace(data, candidate=data.locked), FEW)
    assert found.withheld  # these are few matches
    for one in (found, replace(found, withheld=False)):
        assert one.deciding["brier"] is not None
        shown = one.shown()
        assert (shown.deciding, shown.ends_hidden) == ({}, True)
        assert shown.shown() == shown


def test_a_cycle_without_a_candidate_has_no_comparison(data: CycleData) -> None:
    with pytest.raises(ValueError, match="no candidate"):
        compare_candidate(data, FEW)
