# SPDX-License-Identifier: AGPL-3.0-or-later
"""The team weight: parity at 0.5, the arithmetic at another value, and its loud failures."""

import copy
import random
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from itertools import product
from typing import Any

import pytest
from open_engine import (
    Config,
    GameFormat,
    Match,
    MatchType,
    PrequentialPrediction,
    RatingEngine,
    RatingFormat,
    RejectionReason,
    ScoringType,
    calibrate_win_probability,
    expected_point_share,
    ledger_order,
    match_win_probability,
)

from conftest import engine_match, player
from open_evaluation import candidate as candidates
from open_evaluation import team_weight
from open_evaluation.candidate import candidate_lock, check_candidate_rule, parity_holds
from open_evaluation.cycle_plan import CyclePlanError, InRepositoryCandidate
from open_evaluation.eligibility import DOUBLES_FAMILY
from open_evaluation.engine_run import PredictionError, predict_candidate, rate_candidate
from open_evaluation.predict import predict, rate
from open_evaluation.release import EngineRecord, Release
from open_evaluation.source import Package
from open_evaluation.standin import generate
from open_evaluation.team_weight import TeamWeightError, predict_weighted, rate_weighted
from score_data import records_of

V1, V2 = Config.published("v1"), Config.published("v2")
SCALES = {ScoringType.SIDE_OUT: 1.7, ScoringType.RALLY: 2.3}
# Other scales, and a win that counts beside the points.
OTHER = replace(V1, params_version=None, scale_by_scoring=SCALES, win_weight=0.25)
HALF, W = {"w": 0.5}, {"w": 0.6}
RELEASE = Release("1.2.0", "4" * 64, "v2", V2.parameter_fingerprint())
PACKAGE = Package("0.1.0", "6" * 64)


# The matches.


def one_game(rng: random.Random, rules: GameFormat) -> tuple[int, int]:
    """A game that these rules allow. Every third one goes past its target or to its cap."""
    target, margin = rules.points_to, rules.win_by
    high, low = target, rng.randrange(target - margin + 1)
    if rng.random() < 1 / 3:
        high, low = target + margin, target
        if rules.cap is not None and high >= rules.cap:
            high, low = rules.cap, rules.cap - 1
    return (high, low) if rng.random() < 0.5 else (low, high)


def games(rng: random.Random, rules: GameFormat, best_of: int) -> tuple[tuple[int, int], ...]:
    played: list[tuple[int, int]] = []
    while max(sum(a > b for a, b in played), sum(a < b for a, b in played)) <= best_of // 2:
        played.append(one_game(rng, rules))
    return tuple(played)


def every_kind() -> list[Match]:
    """Matches of twelve players under every rule that the engine accepts, in a mixed order.

    The last ones are self-reported by the same teams, more often than the engine counts.
    """
    rng = random.Random(14)
    kinds = product(sorted(V1.allowed_game_formats), (1, 2, 3), (False, True), (1, 3, 5))
    ledger = []
    for (scoring, points), win_by, capped, best_of in kinds:
        rules = GameFormat(scoring, points, win_by, points + 2 if capped else None)
        for form in RatingFormat:
            number, size = len(ledger), form.team_size
            ids = rng.sample(range(1, 13), 2 * size)
            match = engine_match(
                number,
                day=number // 6,
                a=tuple(ids[:size]),
                b=tuple(ids[size:]),
                games=games(rng, rules, best_of),
                rating_format=form,
                match_type=rng.choice(list(MatchType)),
                game_format=rules,
                best_of=best_of,
            )
            # Some of the self-reported ones were confirmed by one team only.
            sides = (match.team_a, match.team_b)[: rng.choice((1, 2, 2))]
            ledger.append(replace(match, confirmed_by=frozenset(side[0] for side in sides)))
    for n in range(7):
        match = engine_match(900 + n, day=20 + n, match_type=MatchType.SELF_REPORTED)
        ledger.append(replace(match, confirmed_by=frozenset({player(1), player(3)})))
    rng.shuffle(ledger)
    return ledger


@pytest.fixture(scope="module")
def ledger() -> list[Match]:
    return every_kind()


def exact(predictions: Iterable[PrequentialPrediction]) -> list[str]:
    """Every digit of every field. Two predictions that are not a number compare as the same."""
    return [repr(one) for one in predictions]


# Parity.


def test_the_invented_ledger_has_every_case(ledger: Sequence[Match]) -> None:
    engine = RatingEngine(V1)
    reasons = {engine.record(match).reason for match in sorted(ledger, key=ledger_order)}
    assert reasons == {
        None,
        RejectionReason.SELF_REPORTED_UNCONFIRMED,
        RejectionReason.SELF_REPORTED_REPEAT_LIMIT,
    }
    rules = {(m.game_format.scoring, m.game_format.points_to) for m in ledger}
    assert rules == V1.allowed_game_formats
    assert {m.game_format.win_by for m in ledger} == {1, 2, 3}
    assert {m.game_format.cap is None for m in ledger} == {True, False}
    assert {m.best_of for m in ledger} == {1, 3, 5}
    assert {m.match_type for m in ledger} == set(MatchType)
    assert {m.rating_format for m in ledger} == set(RatingFormat)


@pytest.mark.parametrize("cfg", [V1, V2, OTHER], ids=["v1", "v2", "other"])
def test_one_half_repeats_the_release_on_every_kind_of_match(
    cfg: Config, ledger: Sequence[Match]
) -> None:
    expected = predict(ledger, cfg)
    assert exact(predict_weighted(ledger, cfg, HALF)) == exact(expected)
    assert any(one.win_probability != one.win_probability for one in expected)
    last = max(match.played_on for match in ledger)
    middle = sorted(match.played_on for match in ledger)[len(ledger) // 2]
    for stop in (middle, last):
        assert rate_weighted(ledger, cfg, HALF, stop) == rate(ledger, cfg, stop)


def test_one_half_repeats_the_release_on_the_stand_in() -> None:
    matches = [record.match for record in generate(1)]
    last = max(match.played_on for match in matches)
    assert exact(predict_weighted(matches, V1, HALF)) == exact(predict(matches, V1))
    assert rate_weighted(matches, V1, HALF, last) == rate(matches, V1, last)


# Another value.


def share(gap: float) -> float:
    """The expected point share of METHOD.md for a team that is better by this gap."""
    return 1 / (1 + 10 ** (-gap / SCALES[ScoringType.SIDE_OUT]))


def k_of(rd: float) -> float:
    return V1.k_min + (V1.k_max - V1.k_min) * (rd - V1.rd_min) / (V1.rd_max - V1.rd_min)


def test_a_prediction_and_an_update_agree_with_a_calculation_by_hand() -> None:
    cfg = replace(V1, params_version=None, scale_by_scoring=SCALES)
    matches = [
        engine_match(1, a=(1, 2), b=(3, 4), games=((11, 2),)),
        engine_match(2, a=(5, 6), b=(7, 8), games=((11, 7),), sequence=1),
        # The weaker player is the first of team A and the second of team B.
        engine_match(3, a=(3, 1), b=(5, 7), games=((6, 11),), sequence=2),
    ]
    # Everybody starts at 3.5, so the first two expect 0.5 at any weight.
    league, start = 0.9, 3.5
    first = k_of(0.8) * league * (11 / 13 - 0.5)
    second = k_of(0.8) * league * (11 / 18 - 0.5)
    rating = {1: start + first, 3: start - first, 5: start + second, 7: start - second}
    w = W["w"]
    team_a = w * rating[3] + (1 - w) * rating[1]
    team_b = w * rating[7] + (1 - w) * rating[5]
    expected = share(team_a - team_b)

    *_, last = predict_weighted(matches, cfg, W)
    assert last.expected == pytest.approx(expected, abs=1e-12)
    raw = match_win_probability(expected, GameFormat(), 1)
    calibration = cfg.win_calibration_by_scoring[ScoringType.SIDE_OUT]
    chance = calibrate_win_probability(raw, calibration)
    assert last.win_probability_raw == pytest.approx(raw, abs=1e-12)
    assert last.win_probability == pytest.approx(chance, abs=1e-12)

    # Each of the four has played one match, so all of them have the same K.
    change = k_of(0.8 * (1 - 0.08 * league)) * league * (6 / 17 - expected)
    after = {
        **{player(n): rating[n] + change for n in (3, 1)},
        **{player(n): rating[n] - change for n in (5, 7)},
    }
    found = rate_weighted(matches, cfg, W, matches[0].played_on)["doubles"]
    assert {name: found[name] for name in after} == pytest.approx(after, abs=1e-12)
    # The mean of a team, and the two weights the other way round, give other numbers.
    for other in (0.5, 1 - w):
        a = other * rating[3] + (1 - other) * rating[1]
        b = other * rating[7] + (1 - other) * rating[5]
        assert abs(share(a - b) - expected) > 1e-3


def test_only_doubles_move_at_another_value(ledger: Sequence[Match]) -> None:
    last = max(match.played_on for match in ledger)
    released, found = rate(ledger, V1, last), rate_weighted(ledger, V1, {"w": 0.9}, last)
    assert found["singles"] == released["singles"]
    assert found["doubles"].keys() == released["doubles"].keys()
    assert all(found["doubles"][name] != one for name, one in released["doubles"].items())


def test_the_same_matches_are_predicted_at_any_value(ledger: Sequence[Match]) -> None:
    rules = {match.match_id: match for match in ledger}
    found = predict_weighted(ledger, V1, {"w": 0.9})
    assert [one.match_id for one in found] == [one.match_id for one in predict(ledger, V1)]
    for one in found:
        match = rules[one.match_id]
        assert match.rating_format in DOUBLES_FAMILY
        assert match.game_format.scoring is ScoringType.SIDE_OUT


# An engine that this code does not know.


def both_fail(matches: Sequence[Match], reason: str) -> None:
    for run in (
        lambda: predict_weighted(matches, V1, W),
        lambda: rate_weighted(matches, V1, W, max(match.played_on for match in matches)),
    ):
        with pytest.raises(TeamWeightError, match=reason) as caught:
            run()
        assert "TEST" not in str(caught.value)


def test_an_unknown_engine_is_refused_with_what_to_do(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(team_weight.open_engine, "__version__", "9.0.0")
    both_fail([engine_match(1)], "9.0.0.*team_weight.py.*KNOWN_ENGINES.*RUNBOOK.md")


@pytest.mark.parametrize("skipped", [RatingFormat.DOUBLES, RatingFormat.MIXED_DOUBLES])
def test_an_engine_that_no_longer_calls_the_step_is_found(
    skipped: RatingFormat, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A match of mixed doubles has two updates, and each of them has to use the weight."""
    real = RatingEngine._compute

    def compute(self: RatingEngine, match: Match, form: RatingFormat, *rest: Any) -> Any:
        if form is not skipped:
            return real(self, match, form, *rest)
        plain = copy.copy(self)
        plain.__class__ = RatingEngine
        return real(plain, match, form, *rest)

    monkeypatch.setattr(RatingEngine, "_compute", compute)
    both_fail([engine_match(1, rating_format=RatingFormat.MIXED_DOUBLES)], "team weight")


@pytest.mark.parametrize(
    "changed",
    [
        lambda a, b, scale: 1 - expected_point_share(a, b, scale),
        lambda a, b, scale: expected_point_share(a, b, scale) + 1e-11,
    ],
    ids=["of the other team", "a little off"],
)
def test_an_engine_that_hands_over_another_surprise_is_found(
    changed: Callable[[float, float, float], float], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("open_engine._engine.expected_point_share", changed)
    # In the first match everybody has the same rating, so both teams expect one half.
    both_fail([engine_match(1), engine_match(2, day=1)], "surprise")


def test_a_score_shows_the_message_of_a_loud_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """A score wraps an error of the code, and drops a message that could hold a code."""
    monkeypatch.setattr("open_engine._engine.expected_point_share", lambda a, b, scale: 0.4)
    records = records_of([engine_match(1)])
    day = records[0].match.played_on
    reason = "TeamWeightError: the engine's surprise is not .* team_weight.py assumes"
    with pytest.raises(PredictionError, match=reason):
        predict_candidate(planned(**W), records, V1, None, day)
    with pytest.raises(PredictionError, match=reason):
        rate_candidate(planned(**W), records, V1, None, day)


# The registered candidate.


def planned(**setting: object) -> InRepositoryCandidate:
    return InRepositoryCandidate(
        "in_repository", "team-weight", setting, PACKAGE.version, PACKAGE.sha256, RELEASE
    )


def test_the_registered_code_repeats_the_release() -> None:
    assert parity_holds(planned(**W), RELEASE)
    entry = candidates.registered(planned(**W))
    assert (entry.no_change, entry.changes_parameter) == (HALF, True)
    match = engine_match(1)
    assert entry.predict([match], V1, W) == predict_weighted([match], V1, W)
    assert entry.ratings is rate_weighted


@pytest.mark.parametrize("w", [0.5000001, 0.6, 0.9999999])
def test_a_weight_between_one_half_and_one_is_taken(w: float) -> None:
    check_candidate_rule(planned(w=w), "parameter-set")


@pytest.mark.parametrize(
    "setting",
    [
        {},
        {"w": 0.5},
        {"w": 1},
        {"w": 0.4},
        {"w": 1.5},
        {"w": -0.6},
        {"w": float("nan")},
        {"w": "0.6"},
        {"w": True},
        {"w": None},
        {"w": [0.6]},
        {"weight": 0.6},
        {"w": 0.6, "x": 1},
    ],
    ids=str,
)
def test_another_setting_is_refused(setting: dict[str, object]) -> None:
    with pytest.raises(CyclePlanError, match=r"setting.* w,.* above 0\.5 and below 1"):
        check_candidate_rule(planned(**setting), "parameter-set")


def test_a_lock_on_an_unknown_engine_says_what_to_do(monkeypatch: pytest.MonkeyPatch) -> None:
    """The parity test takes every error of the code as a difference, so this comes before it."""
    monkeypatch.setattr(team_weight.open_engine, "__version__", "9.0.0")
    # It says nothing on the plan, so a lock in place of a late one does not drop the plan.
    check_candidate_rule(planned(**W), "parameter-set")
    with pytest.raises(TeamWeightError, match="9.0.0.*KNOWN_ENGINES"):
        candidate_lock(planned(**W), EngineRecord(RELEASE, "2" * 64), PACKAGE, None)
