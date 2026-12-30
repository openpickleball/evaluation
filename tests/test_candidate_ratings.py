# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rating of each player under the locked release and under each kind of candidate."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from open_engine import Config, Match, RatingFormat, replay

from conftest import engine_match, player
from few_matches import plan
from open_evaluation.candidate import (
    IN_REPOSITORY,
    CandidateError,
    InRepository,
    gives_ratings,
    parity_holds,
)
from open_evaluation.cycle_data import CycleData, build_cycle_data
from open_evaluation.cycle_plan import Candidate, InRepositoryCandidate, ParametersCandidate
from open_evaluation.engine_run import PredictionError, rate_candidate, rate_release
from open_evaluation.predict import predict, rate
from open_evaluation.standin import generate
from score_data import CFG, LOCK, RELEASE, STOP, plan_with, records_of, small_ledger
from test_candidate import changed_fingerprint, engine_candidate, make_wheel

KINDS = ("parameters", "engine", "in_repository")
START_RATING = 3.6


@pytest.fixture(autouse=True)
def enough_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    """The cycles here are small, and one without a result needs no ratings.

    With 1 as the limit, no number of calls that are not even is too few either.
    """
    monkeypatch.setattr("open_evaluation.cycle_data.MIN_MATCHES", 1)
    monkeypatch.setattr("open_evaluation.stand_outs.MIN_MATCHES", 1)


def ledger(*, later: bool = False) -> list[Match]:
    """Doubles of four players and singles of two of them, and maybe matches after the stop."""
    singles = [
        engine_match(50 + n, day=n, a=(1,), b=(2,), rating_format=RatingFormat.SINGLES)
        for n in (2, 4)
    ]
    after = [
        engine_match(60, day=41, a=(1, 9), b=(2, 3), games=((11, 0),)),
        engine_match(61, day=42, a=(1,), b=(8,), rating_format=RatingFormat.SINGLES),
    ]
    return [*small_ledger(), *singles, *(after if later else ())]


def with_start(cfg: Config, start: float) -> Config:
    return replace(cfg, params_version=None, default_rating=start)


def code_ratings(
    matches: Sequence[Match], cfg: Config, setting: Mapping[str, Any], stop: date
) -> dict[str, dict[str, float]]:
    """Code in this repository that starts every player at its setting."""
    return rate(matches, with_start(cfg, setting["start"]), stop)


def code_predictions(matches: Sequence[Match], cfg: Config, setting: Mapping[str, Any]) -> Any:
    return predict(matches, with_start(cfg, setting["start"]))


def register(patch: pytest.MonkeyPatch, ratings: Any = code_ratings) -> None:
    entry = InRepository(code_predictions, {"start": CFG.default_rating}, True, ratings)
    patch.setitem(IN_REPOSITORY, "test", entry)


def in_repository(start: float = START_RATING) -> InRepositoryCandidate:
    return InRepositoryCandidate(
        "in_repository", "test", {"start": start}, "0.1.0", "6" * 64, RELEASE
    )


def candidate_of(
    kind: str, folder: Path, patch: pytest.MonkeyPatch, start: float
) -> tuple[Candidate, Path | None]:
    """A candidate of this kind that starts every player there, and its wheel."""
    register(patch)
    changes = {"default_rating": start}
    fingerprint = changed_fingerprint(changes)
    if kind == "parameters":
        return ParametersCandidate(kind, RELEASE.parameter_set, changes, fingerprint, RELEASE), None
    if kind == "engine":
        wheel = make_wheel(folder / "engine.whl")
        given = {"parameters": changes, "parameter_fingerprint": fingerprint}
        return engine_candidate(wheel, **given), wheel
    return in_repository(start), None


def cycle(matches: Sequence[Match], candidate: Candidate, wheel: Path | None) -> CycleData:
    return build_cycle_data(
        records_of(matches),
        lock_date=LOCK,
        stop=STOP,
        cfg=CFG,
        plan=plan_with(candidate),
        wheel=wheel,
    )


@pytest.mark.parametrize("kind", KINDS)
def test_each_kind_is_rated_with_its_own_settings(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate, wheel = candidate_of(kind, tmp_path, monkeypatch, START_RATING)
    data = cycle(ledger(), candidate, wheel)
    engine = replay(ledger(), cfg=with_start(CFG, START_RATING), as_of=STOP)
    expected = {
        form.value: {
            name: one.ratings[form].rating
            for name, one in engine.players.items()
            if form in one.ratings
        }
        for form in (RatingFormat.DOUBLES, RatingFormat.SINGLES)
    }
    # Every digit, also after the way through another process.
    assert data.candidate_ratings == expected
    assert data.locked_ratings == rate_release(ledger(), CFG, STOP)
    assert set(expected["doubles"]) == {player(n) for n in range(1, 5)}
    assert set(expected["singles"]) == {player(1), player(2)}
    for form in ("doubles", "singles"):
        locked, own = data.locked_ratings[form], data.candidate_ratings[form]
        assert all(locked[name] != own[name] for name in own)


@pytest.mark.parametrize("kind", KINDS)
def test_the_same_settings_give_exactly_the_same_ratings(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate, wheel = candidate_of(kind, tmp_path, monkeypatch, CFG.default_rating)
    data = cycle(ledger(), candidate, wheel)
    assert data.candidate_ratings == data.locked_ratings


@pytest.mark.parametrize("kind", KINDS)
def test_a_match_after_the_stop_changes_no_rating(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    candidate, wheel = candidate_of(kind, tmp_path, monkeypatch, START_RATING)
    seen: list[date] = []

    def ratings(matches: Sequence[Match], *given: Any) -> Any:
        seen.extend(match.played_on for match in matches)
        return code_ratings(matches, *given)

    register(monkeypatch, ratings)
    # The functions keep to the stop themselves, also when a caller gives them more.
    found = [
        rate_candidate(candidate, records_of(ledger(later=later)), CFG, wheel, STOP)
        for later in (False, True)
    ]
    assert found[0] == found[1]
    assert rate_release(ledger(), CFG, STOP) == rate_release(ledger(later=True), CFG, STOP)
    assert all(day <= STOP for day in seen)
    data = cycle(ledger(later=True), candidate, wheel)
    assert (data.candidate_ratings, data.locked_ratings) == (
        found[0],
        rate_release(ledger(), CFG, STOP),
    )


def test_both_sides_are_read_on_the_stopping_date() -> None:
    """Reliability falls with the days, and the rating itself comes from a replay as of then."""
    engine = replay(ledger(), cfg=CFG, as_of=STOP)
    found = rate_release(ledger(), CFG, STOP)["doubles"]
    assert found == {
        name: one.ratings[RatingFormat.DOUBLES].rating for name, one in engine.players.items()
    }


def test_a_cycle_without_a_candidate_has_no_ratings() -> None:
    data = build_cycle_data(
        records_of(ledger()), lock_date=LOCK, stop=STOP, cfg=CFG, plan=plan("none"), wheel=None
    )
    assert (data.locked_ratings, data.candidate_ratings) == (None, None)


def test_a_rating_in_a_category_is_left_out() -> None:
    category = engine_match(70, day=5, rating_format=RatingFormat.MIXED_DOUBLES)
    engine = replay([*ledger(), category], cfg=CFG, as_of=STOP)
    assert any(RatingFormat.MIXED_DOUBLES in one.ratings for one in engine.players.values())
    assert set(rate_release([*ledger(), category], CFG, STOP)) == {"doubles", "singles"}


# Code in this repository.


def test_code_that_gives_no_ratings_has_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(code_predictions, {"start": 1}, True))
    assert not gives_ratings(in_repository())
    assert rate_candidate(in_repository(), records_of(ledger()), CFG, None, STOP) is None
    assert cycle(ledger(), in_repository(), None).candidate_ratings is None
    register(monkeypatch)
    assert gives_ratings(in_repository())


def test_code_that_this_package_does_not_have_gives_none() -> None:
    assert not gives_ratings(in_repository())


def test_every_other_kind_gives_ratings(tmp_path: Path) -> None:
    wheel = make_wheel(tmp_path / "engine.whl")
    assert gives_ratings(engine_candidate(wheel))


@pytest.mark.parametrize(
    "edit",
    [
        lambda found: found | {"doubles": found["doubles"] | {player(1): math.nan}},
        lambda found: found | {"doubles": found["doubles"] | {player(1): math.inf}},
        lambda found: found | {"doubles": found["doubles"] | {player(1): "3.5"}},
        lambda found: found | {"doubles": found["doubles"] | {player(1): True}},
        lambda found: found | {"doubles": found["doubles"] | {player(1): None}},
        lambda found: found | {"doubles": found["doubles"] | {player(1): 10**400}},
        lambda found: found | {"doubles": found["doubles"] | {player(77): 3.5}},
        lambda found: found | {"doubles": found["doubles"] | {1: 3.5}},
        lambda found: found | {"doubles": [player(1)]},
        lambda found: {"doubles": found["doubles"]},
        lambda found: None,
        lambda found: player(1),
    ],
)
def test_ratings_that_cannot_be_used_are_refused(
    edit: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    register(monkeypatch, lambda *given: edit(code_ratings(*given)))
    with pytest.raises(PredictionError) as caught:
        rate_candidate(in_repository(), records_of(ledger()), CFG, None, STOP)
    assert "TEST" not in str(caught.value)


def test_a_player_of_a_later_match_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    def later(*given: Any) -> Any:
        found = code_ratings(*given)
        return found | {"singles": found["singles"] | {player(8): 3.5}}

    register(monkeypatch, later)
    with pytest.raises(PredictionError, match="a player who is not in the ledger"):
        rate_candidate(in_repository(), records_of(ledger(later=True)), CFG, None, STOP)


def test_a_category_that_the_code_gives_is_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    extra = {"mixed_doubles": {player(1): 4.0}}
    register(monkeypatch, lambda *given: code_ratings(*given) | extra)
    found = rate_candidate(in_repository(), records_of(ledger()), CFG, None, STOP)
    assert found == code_ratings(ledger(), CFG, {"start": START_RATING}, STOP)


@pytest.mark.parametrize("code", ["P-TEST-0001", "p-test-0001", "P TEST 0001", "S-invented-app-1"])
@pytest.mark.parametrize("part", ["predict", "ratings"])
def test_code_that_fails_shows_no_code_of_a_player(
    part: str, code: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*given: Any) -> Any:
        raise KeyError(code)

    parts = {"predict": code_predictions, "ratings": code_ratings} | {part: fail}
    entry = InRepository(parts["predict"], {"start": 3.5}, True, parts["ratings"])
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)
    with pytest.raises(PredictionError, match="KeyError") as caught:
        cycle(ledger(), in_repository(), None)
    assert "0001" not in str(caught.value) and "app-1" not in str(caught.value)
    # Else Python prints the first error too.
    assert caught.value.__suppress_context__


# An engine of its own.


@pytest.mark.parametrize("code", ["P-TEST-0001", "p-test-0001", "P TEST 0001"])
def test_an_engine_that_fails_shows_no_code_of_a_player(code: str, tmp_path: Path) -> None:
    edit = f"""
def _fail(self):
    raise ValueError("no rating for {code}")
Config.parameter_fingerprint = _fail
"""
    wheel = make_wheel(tmp_path / "engine.whl", edit=edit)
    with pytest.raises(PredictionError, match="the candidate's engine failed") as caught:
        rate_candidate(engine_candidate(wheel), records_of(ledger()), CFG, wheel, STOP)
    assert "0001" not in str(caught.value)


@pytest.mark.parametrize("value", ["float('nan')", "'3.5'", "None"])
def test_an_engine_whose_ratings_cannot_be_used_is_refused(value: str, tmp_path: Path) -> None:
    edit = f"""
import atexit, json, sys
def _instead():
    print(json.dumps({{"doubles": {{"P-TEST-0001": {value}}}, "singles": {{}}}}))
_shown = sys.stdout.write
sys.stdout.write = lambda text: 0
def _at_end():
    sys.stdout.write = _shown
    _instead()
atexit.register(_at_end)
"""
    wheel = make_wheel(tmp_path / "engine.whl", edit=edit)
    with pytest.raises(PredictionError, match="finite number") as caught:
        rate_candidate(engine_candidate(wheel), records_of(ledger()), CFG, wheel, STOP)
    assert "TEST" not in str(caught.value)


def test_an_engine_that_prints_something_else_gives_no_ratings(tmp_path: Path) -> None:
    wheel = make_wheel(tmp_path / "engine.whl", edit='print("hello")\n')
    with pytest.raises(PredictionError, match="printed something"):
        rate_candidate(engine_candidate(wheel), records_of(ledger()), CFG, wheel, STOP)


def test_only_the_engine_and_settings_of_the_plan_are_run(tmp_path: Path) -> None:
    wheel = make_wheel(tmp_path / "engine.whl")
    plan, records = engine_candidate(wheel), records_of(ledger())
    with pytest.raises(CandidateError, match="--candidate-wheel"):
        rate_candidate(plan, records, CFG, None, STOP)
    with pytest.raises(PredictionError, match="fingerprint"):
        rate_candidate(replace(plan, parameter_fingerprint="0" * 16), records, CFG, wheel, STOP)
    make_wheel(wheel, edit="# changed\n")
    with pytest.raises(CandidateError, match="wheel sha256"):
        rate_candidate(plan, records, CFG, wheel, STOP)


# The parity of code in this repository.


@pytest.mark.parametrize(
    ("ratings", "holds"),
    [
        (code_ratings, True),
        (lambda *given: code_ratings(*given) | {"mixed_doubles": {}}, True),
        (lambda ledger, cfg, setting, day: rate(ledger, with_start(cfg, 3.6), day), False),
        (lambda *given: {"doubles": {}, "singles": {}}, False),
        (lambda *given: None, False),
        (lambda *given: 1 / 0, False),
    ],
)
def test_code_must_also_repeat_the_ratings_of_the_release(
    ratings: Any, holds: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:60])
    register(monkeypatch, ratings)
    assert parity_holds(in_repository(), RELEASE) is holds
