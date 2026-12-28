# SPDX-License-Identifier: AGPL-3.0-or-later
"""The fit of the team weight: its arithmetic, its intervals and when it offers a value."""

import math
import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

import pytest
from open_engine import Config, Match, MatchType, PrequentialPrediction

from conftest import engine_match
from made_up_leagues import league
from open_evaluation import OpenEvalError, weight_fit
from open_evaluation.eligibility import eligible
from open_evaluation.intervals import Interval, IntervalError, date_interval, two_way_interval
from open_evaluation.predict import predict
from open_evaluation.standin import generate
from open_evaluation.team_weight import predict_weighted
from open_evaluation.weight_fit import (
    GRID,
    GridFit,
    Reason,
    WeightFit,
    explain,
    fit_grid,
    fit_team_weight,
    shown,
    verdict,
)

V1 = Config.published("v1")
STEP = 0.1


@pytest.fixture(scope="module")
def strong() -> list[Match]:
    """Matches in which the weaker player counts for three quarters."""
    return league(0.75, 26)


@pytest.fixture(scope="module")
def fitted(strong: list[Match]) -> WeightFit:
    return fit_team_weight(strong, V1, jobs=8)


@pytest.fixture
def one_k(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the release's own K, for a test that does not look at the others."""
    monkeypatch.setattr(weight_fit, "K_FACTORS", (1.0,))


# The arithmetic.


def bowls(*lowest: tuple[float, float, float]) -> list[list[float]]:
    """The losses of some matches at each weight. Each has its own depth, bend and best weight."""
    return [[depth + bend * (w - best) ** 2 for depth, bend, best in lowest] for w in GRID]


# The fit is sum(bend * best) / sum(bend) = 0.625, between the grid values 0.6 and 0.7.
THREE = bowls((0.011, 0.5, 0.45), (0.023, 1.25, 0.71), (0.037, 0.75, 0.6))
FIT = (0.5 * 0.45 + 1.25 * 0.71 + 0.75 * 0.6) / 2.5


def test_the_fit_is_the_lowest_point_of_the_parabola() -> None:
    found = fit_grid(THREE)
    assert found.best == 0.6
    assert found.fit == pytest.approx(FIT, abs=1e-12)
    assert found.losses == pytest.approx([math.fsum(row) / 3 for row in THREE], abs=1e-15)


def test_the_value_of_each_match_agrees_with_a_calculation_by_hand() -> None:
    """A match's slope at the fit is 2 * bend * (fit - best). The mean loss bends by 2 * 2.5 / 3."""
    slopes = [2 * bend * (FIT - best) for bend, best in ((0.5, 0.45), (1.25, 0.71), (0.75, 0.6))]
    assert math.fsum(slopes) == pytest.approx(0, abs=1e-12)
    expected = [FIT - slope / (2 * 2.5 / 3) for slope in slopes]
    found = fit_grid(THREE)
    assert found.values == pytest.approx(expected, abs=1e-12)
    assert len({round(value, 2) for value in expected}) == 3


@pytest.mark.parametrize("best", [0.0, 1.0])
def test_a_best_weight_at_an_end_of_the_grid_gives_no_fit(best: float) -> None:
    found = fit_grid(bowls((0.01, 0.3, best), (0.02, 0.4, best)))
    assert (found.best, found.fit, found.values) == (best, None, None)


def test_losses_that_the_weight_does_not_change_give_no_fit() -> None:
    noise = [[0.01 + 1e-17 * n, 0.02] for n in range(11)]
    found = fit_grid(noise)
    assert (found.best, found.fit, found.values) == (None, None, None)


def test_of_equal_losses_the_one_nearest_to_one_half_is_the_best() -> None:
    rows = [[value] for value in (5, 1, 4, 3, 2, 2, 1, 3, 4, 1, 5)]
    assert fit_grid(rows).best == 0.6


# The matches and the replays.


def predictions(matches: Sequence[Match], w: float) -> list[PrequentialPrediction]:
    scored = {match.match_id for match in eligible(matches, V1)}
    return [one for one in predict_weighted(matches, V1, {"w": w}) if one.match_id in scored]


def test_the_loss_is_of_the_point_share_over_the_eligible_matches(
    fitted: WeightFit, strong: list[Match]
) -> None:
    for w, loss in zip(GRID, fitted.losses, strict=True):
        found = predictions(strong, w)
        assert fitted.matches == len(found) < len(strong)
        errors = [(one.expected - one.actual) ** 2 for one in found]
        assert loss == pytest.approx(math.fsum(errors) / len(errors), abs=1e-15)
    assert fitted.dates == len({one.played_on for one in found})


def test_a_match_that_the_engine_does_not_count_is_not_in_the_loss(one_k: None) -> None:
    refused = engine_match(999, day=300, match_type=MatchType.SELF_REPORTED)
    matches = [*league(0.75, 10), refused]
    assert refused in eligible(matches, V1)
    assert refused.match_id not in {one.match_id for one in predict(matches, V1)}
    assert fit_team_weight(matches, V1, 1) == fit_team_weight(matches[:-1], V1, 1)


def test_the_order_of_the_ledger_changes_nothing(one_k: None) -> None:
    matches = league(0.75, 10)
    mixed = random.Random(3).sample(matches, len(matches))
    assert fit_team_weight(mixed, V1, 1) == fit_team_weight(matches, V1, 1)


def test_the_number_of_jobs_changes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(weight_fit, "K_FACTORS", (0.8, 1.0))
    matches = league(0.75, 10)
    assert fit_team_weight(matches, V1, 3) == fit_team_weight(matches, V1, 1)


@pytest.mark.parametrize("gap", [0.3, 0.6])
def test_weights_that_score_other_matches_are_refused(gap: float, one_k: None) -> None:
    """The engine's filter on the gap of partners reads the ratings, and they follow the weight."""
    cfg = replace(V1, params_version=None, max_doubles_partner_gap=gap)
    matches = league(0.75, 8)
    wanted = {match.match_id for match in eligible(matches, cfg)}
    runs = [
        [one.match_id for one in predict_weighted(matches, cfg, {"w": w}) if one.match_id in wanted]
        for w in GRID
    ]
    assert any(run != runs[0] for run in runs)
    with pytest.raises(OpenEvalError, match="other matches at another weight") as caught:
        fit_team_weight(matches, cfg, 1)
    assert "TEST" not in str(caught.value)


def test_other_matches_are_found_when_their_number_is_the_same(
    one_k: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def one_less(ledger: Sequence[Match], cfg: Config, setting: dict[str, float]) -> list:
        found = predict_weighted(ledger, cfg, setting)
        return found[:-1] if setting["w"] < 0.5 else [*found[:-2], found[-1]]

    monkeypatch.setattr(weight_fit, "predict_weighted", one_less)
    with pytest.raises(OpenEvalError, match="other matches at another weight"):
        fit_team_weight(league(0.75, 8), V1, 1)


# The intervals.


def losses_of(matches: Sequence[Match]) -> tuple[list[PrequentialPrediction], list[list[float]]]:
    rows = [predictions(matches, w) for w in GRID]
    return rows[0], [[(one.expected - one.actual) ** 2 for one in row] for row in rows]


def test_the_two_intervals_are_those_of_the_values(fitted: WeightFit, strong: list[Match]) -> None:
    matches, losses = losses_of(strong)
    values = fit_grid(losses).values
    assert values is not None and fitted.two_way is not None and fitted.by_date is not None
    assert fitted.two_way == two_way_interval(matches, values)
    assert fitted.by_date == date_interval(matches, values)
    assert abs(fitted.two_way.low - fitted.by_date.low) > 1e-4
    for one in (fitted.two_way, fitted.by_date):
        assert one.estimate == pytest.approx(fitted.fit, abs=1e-12)


def test_the_values_give_the_change_of_a_real_refit() -> None:
    """Some dates count more and others less, as in a resample. The loss is then minimized again.

    The error of the values has to fall with the square of the change of the weights.
    """
    matches, losses = losses_of(league(0.75, 12))
    found = fit_grid(losses)
    assert found.values is not None and found.fit is not None and found.best is not None
    middle = GRID.index(found.best)
    rng = random.Random(5)
    days = [rng.choice([one.played_on for one in matches]) for _ in {m.played_on for m in matches}]
    drawn = Counter(days)

    def error(size: float) -> tuple[float, float]:
        weights = [1 + size * (drawn[one.played_on] - 1) for one in matches]
        total = math.fsum(weights)
        low, mid, high = (
            math.fsum(w * loss for w, loss in zip(weights, losses[n], strict=True)) / total
            for n in (middle - 1, middle, middle + 1)
        )
        refit = found.best - STEP * (high - low) / (2 * (high - 2 * mid + low))
        pairs = zip(weights, found.values, strict=True)
        return refit - found.fit, math.fsum(w * v for w, v in pairs) / total - refit

    change, first = error(0.1)
    _, second = error(0.01)
    assert abs(change) > 1e-4
    assert abs(first) < 0.1 * abs(change)
    assert abs(second) < abs(first) / 50


# The verdict.


def test_a_real_effect_is_found_and_offered(fitted: WeightFit) -> None:
    assert fitted.reason is None and fitted.fit is not None and fitted.two_way is not None
    assert fitted.offered == round(fitted.fit, 2)
    assert 0.65 < fitted.offered < 0.85
    assert fitted.two_way.low > 0.5


def test_the_other_k_values_are_information_only(
    fitted: WeightFit, strong: list[Match], one_k: None
) -> None:
    other = fitted.other_k
    assert other is not None and other.k_min_factor in (0.8, 0.9, 1.0, 1.1, 1.2)
    assert other.k_max_factor in (0.8, 0.9, 1.0, 1.1, 1.2)
    assert other.loss < min(fitted.losses)
    cfg = replace(
        V1,
        params_version=None,
        k_min=V1.k_min * other.k_min_factor,
        k_max=V1.k_max * other.k_max_factor,
    )
    alone = fit_team_weight(strong, cfg, 1)
    assert (other.loss, other.best, other.fit) == (min(alone.losses), alone.best, alone.fit)
    released = fit_team_weight(strong, V1, 1)
    assert released.other_k is not None and released.other_k.k_min_factor == 1.0
    assert replace(released, other_k=None) == replace(fitted, other_k=None)


def test_the_stand_in_has_no_effect_to_offer(one_k: None) -> None:
    found = fit_team_weight([record.match for record in generate(1)], V1, 1)
    assert found.offered is None
    assert found.reason in ("grid_end", "not_above")


def test_too_few_matches_give_no_value_even_with_an_effect(one_k: None) -> None:
    found = fit_team_weight(league(0.75, 20), V1, 1)
    assert found.two_way is not None and found.two_way.low > 0.5
    assert (found.offered, found.reason) == (None, "too_few_matches")
    assert explain(found) == f"There are {found.matches} matches to fit on, and 400 are needed."


def test_a_ledger_without_a_match_to_fit_on_is_no_error(one_k: None) -> None:
    for matches in ([], [engine_match(1)]):
        found = fit_team_weight(matches, V1, 1)
        assert (found.matches, found.losses, found.fit) == (0, (), None)
        assert found.reason == "too_few_matches"


def test_matches_of_one_date_give_no_interval(one_k: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(weight_fit, "MIN_MATCHES", 5)
    first = league(0.75, 4)
    last = max(match.played_on for match in first)
    # Everybody has five matches after the second night, so only the last one is moved together.
    monkeypatch.setattr(
        weight_fit, "eligible", lambda matches, cfg: [m for m in matches if m.played_on == last]
    )
    found = fit_team_weight(first, V1, 1)
    assert (found.two_way, found.by_date, found.reason) == (None, None, "one_date")


@pytest.mark.parametrize("nights", [2, 3, 4])
def test_so_few_dates_give_no_date_interval(
    nights: int, one_k: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(weight_fit, "MIN_MATCHES", 5)
    ledger = league(0.75, 8)
    dates = sorted({match.played_on for match in ledger})[-nights:]
    monkeypatch.setattr(
        weight_fit, "eligible", lambda matches, cfg: [m for m in matches if m.played_on in dates]
    )
    found = fit_team_weight(ledger, V1, 1)
    assert (found.dates, found.by_date is None) == (nights, nights < 4)
    assert found.two_way is not None and found.reason != "one_date"


def test_a_fit_without_a_two_way_interval_offers_nothing(
    one_k: None, monkeypatch: pytest.MonkeyPatch, strong: list[Match]
) -> None:
    """As for the same four players on three dates or fewer."""

    def none(matches: object, values: object) -> Interval:
        raise IntervalError("no interval")

    monkeypatch.setattr(weight_fit, "two_way_interval", none)
    found = fit_team_weight(strong, V1, 1)
    assert found.fit is not None and found.by_date is not None
    assert (found.two_way, found.offered, found.reason) == (None, None, "one_date")
    assert explain(found) == (
        "All matches are of one date, or of too few dates with the same players, so there is no "
        "two-way interval."
    )


def test_fixed_partners_give_no_weight(one_k: None) -> None:
    found = fit_team_weight(league(0.75, 26, fixed=True), V1, 1)
    assert found.matches >= 400
    assert (found.fit, found.offered, found.reason) == (None, None, "flat")


def test_points_that_follow_the_better_player_give_the_end_of_the_grid(one_k: None) -> None:
    found = fit_team_weight(league(1.4, 26), V1, 1)
    assert (found.best, found.fit, found.reason) == (1.0, None, "grid_end")


def grid(fit: float | None, best: float | None = 0.6) -> GridFit:
    return GridFit((), best, fit, None if fit is None else (fit,))


@pytest.mark.parametrize(
    ("matches", "found", "low", "offered", "reason"),
    [
        (400, grid(0.634), 0.51, 0.63, None),
        (399, grid(0.634), 0.51, None, "too_few_matches"),
        (399, grid(None, None), None, None, "too_few_matches"),
        (400, grid(None, None), None, None, "flat"),
        (400, grid(None, 1.0), None, None, "grid_end"),
        (400, grid(0.634), None, None, "one_date"),
        (400, grid(0.634), 0.5, None, "not_above"),
        (400, grid(0.634), 0.4999999, None, "not_above"),
        (400, grid(0.504), 0.4999999, None, "not_above"),
        # The unrounded end decides, and not the 0.50 that it rounds to.
        (400, grid(0.634), 0.5000001, 0.63, None),
        (400, grid(0.504), 0.5000001, None, "rounded"),
        (400, grid(0.996), 0.9, None, "rounded"),
    ],
)
def test_each_reason_comes_in_its_order(
    matches: int, found: GridFit, low: float | None, offered: float | None, reason: Reason | None
) -> None:
    two_way = None if low is None else Interval(0.634, low, 0.8)
    assert verdict(matches, found, two_way) == (offered, reason)


def test_the_date_interval_does_not_decide(
    one_k: None, monkeypatch: pytest.MonkeyPatch, strong: list[Match]
) -> None:
    low, high = Interval(0.7, 0.45, 0.9), Interval(0.7, 0.6, 0.8)
    monkeypatch.setattr(weight_fit, "two_way_interval", lambda matches, values: low)
    monkeypatch.setattr(weight_fit, "date_interval", lambda matches, values: high)
    assert fit_team_weight(strong, V1, 1).reason == "not_above"
    monkeypatch.setattr(weight_fit, "two_way_interval", lambda matches, values: high)
    monkeypatch.setattr(weight_fit, "date_interval", lambda matches, values: low)
    assert fit_team_weight(strong, V1, 1).reason is None


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0.634, "0.63"),
        (0.5, "0.50"),
        (0.5000001, "0.5000001"),
        (0.4999, "0.4999"),
        (0.496, "0.496"),
        (0.4951, "0.495"),
        (0.4949, "0.49"),
        (-0.123, "-0.12"),
    ],
)
def test_a_number_never_looks_like_one_half_when_it_is_not(value: float, text: str) -> None:
    assert shown(value) == text


def test_the_reason_names_the_numbers_that_decided(fitted: WeightFit) -> None:
    narrow = replace(fitted, offered=None, reason="not_above", two_way=Interval(0.6, 0.4999, 0.7))
    assert explain(narrow) == (
        "The two-way interval runs from 0.4999 to 0.70, so it is not wholly above 0.5."
    )
    assert "0.504" in explain(replace(narrow, fit=0.504, reason="rounded"))
    assert "1.00" in explain(replace(narrow, best=1.0, reason="grid_end"))
    texts = {explain(replace(narrow, reason=one)) for one in ("flat", "one_date", "grid_end")}
    assert len(texts) == 3
    with pytest.raises(ValueError, match="offers a value"):
        explain(fitted)


@pytest.mark.parametrize("value", [-0.001, -0.0049, 0.0, 0.001])
def test_a_number_that_rounds_to_zero_has_no_sign(value: float) -> None:
    assert shown(value) == "0.00"
    assert shown(-0.01) == "-0.01"
