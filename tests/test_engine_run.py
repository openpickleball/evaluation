# SPDX-License-Identifier: AGPL-3.0-or-later
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from open_engine import Config, Match, PrequentialPrediction, RatingFormat

from conftest import DAY, engine_match, match_id
from open_evaluation.candidate import (
    IN_REPOSITORY,
    CandidateError,
    InRepository,
    candidate_lock,
)
from open_evaluation.cycle_plan import ParametersCandidate
from open_evaluation.dataset import InputError
from open_evaluation.engine_run import (
    Prediction,
    PredictionError,
    by_id,
    parse_predictions,
    predict_candidate,
    predictions_csv,
)
from open_evaluation.predict import predict
from score_data import records_of
from test_candidate import (
    CFG,
    CHANGE,
    IN_REPO,
    LOCKED,
    PACKAGE,
    RELEASE,
    changed_fingerprint,
    engine_candidate,
    make_wheel,
)

START = DAY + timedelta(days=10)
SHRINK = {"rd_shrink_per_match": 0.5}
CHANGED_CFG = replace(CFG, params_version=None, **CHANGE)
WRONG_ENGINE = """
import sys as _sys
_sys.path.pop(0)
for _name in [name for name in _sys.modules if name.split(".")[0] == "open_engine"]:
    del _sys.modules[_name]
import open_engine
"""


@pytest.fixture(scope="module")
def ledger() -> list[Match]:
    """A singles match, then a doubles match every second day, some of them in a category."""
    singles = engine_match(1, a=(1,), b=(2,), rating_format=RatingFormat.SINGLES)
    late_singles = replace(singles, match_id=match_id(50), played_on=START)
    teams = [((1, 2), (3, 4)), ((1, 3), (2, 4)), ((1, 4), (2, 3))]
    doubles = [
        engine_match(
            number,
            day=2 * number,
            a=teams[number % 3][0],
            b=teams[number % 3][1],
            games=((11, number % 7),) if number % 4 else ((3, 11),),
            rating_format=RatingFormat.DOUBLES if number % 5 else RatingFormat.MIXED_DOUBLES,
        )
        for number in range(2, 12)
    ]
    return [singles, *doubles[:3], late_singles, *doubles[3:]]


def expected(ledger: Sequence[Match], cfg: Config) -> dict[str, Prediction]:
    return {
        p.match_id: Prediction(p.match_id, p.expected, p.win_probability)
        for p in predict(ledger, cfg, START)
    }


def test_the_engine_of_a_wheel_gives_the_same_predictions_bit_for_bit(
    ledger: list[Match], tmp_path: Path
) -> None:
    wheel = make_wheel(tmp_path / "engine.whl")
    found = predict_candidate(engine_candidate(wheel), records_of(ledger), CFG, wheel, START)
    assert found == expected(ledger, CFG)
    assert len(found) == 7


def test_the_plans_parameters_reach_the_engine_of_a_wheel(
    ledger: list[Match], tmp_path: Path
) -> None:
    wheel = make_wheel(tmp_path / "engine.whl")
    plan = engine_candidate(
        wheel, parameters=CHANGE, parameter_fingerprint=changed_fingerprint(CHANGE)
    )
    found = predict_candidate(plan, records_of(ledger), CFG, wheel, START)
    assert found == expected(ledger, CHANGED_CFG)


def test_an_edited_engine_changes_only_its_own_predictions(
    ledger: list[Match], tmp_path: Path
) -> None:
    edit = """
from dataclasses import replace as _replace
_published = Config.published
Config.published = lambda label: _replace(
    _published(label), params_version=None, rd_shrink_per_match=0.5
)
"""
    before = expected(ledger, CFG)
    wheel = make_wheel(tmp_path / "engine.whl", edit=edit)
    plan = engine_candidate(wheel, parameter_fingerprint=changed_fingerprint(SHRINK))
    found = predict_candidate(plan, records_of(ledger), CFG, wheel, START)
    assert found == expected(ledger, replace(CFG, params_version=None, **SHRINK))
    assert found != before
    assert expected(ledger, Config.published("v1")) == before


def test_a_wheel_that_brings_in_another_engine_is_refused(
    ledger: list[Match], tmp_path: Path
) -> None:
    wheel = make_wheel(tmp_path / "engine.whl", edit=WRONG_ENGINE)
    plan = engine_candidate(wheel)
    with pytest.raises(PredictionError, match="not imported from the candidate's folder"):
        predict_candidate(plan, records_of(ledger), CFG, wheel, START)
    # The lock finds it too, before the cycle is spent.
    with pytest.raises(CandidateError, match="not imported from the candidate's folder"):
        candidate_lock(plan, LOCKED, PACKAGE, wheel)


def test_only_the_wheel_of_the_plan_is_run(ledger: list[Match], tmp_path: Path) -> None:
    wheel = make_wheel(tmp_path / "engine.whl")
    plan = engine_candidate(wheel)
    records = records_of(ledger)
    with pytest.raises(CandidateError, match="--candidate-wheel"):
        predict_candidate(plan, records, CFG, None, START)
    with pytest.raises(PredictionError, match="fingerprint"):
        predict_candidate(replace(plan, parameter_fingerprint="0" * 16), records, CFG, wheel, START)
    make_wheel(wheel, edit="# changed\n")
    with pytest.raises(CandidateError, match="wheel sha256"):
        predict_candidate(plan, records, CFG, wheel, START)


def test_a_failing_engine_gives_its_last_words_without_a_code(
    ledger: list[Match], tmp_path: Path
) -> None:
    edit = """
def _fail(self):
    raise ValueError("no rating for P-TEST-0001 in M-TEST-0000-0002")
Config.parameter_fingerprint = _fail
"""
    wheel = make_wheel(tmp_path / "engine.whl", edit=edit)
    with pytest.raises(PredictionError, match="no rating for") as caught:
        predict_candidate(engine_candidate(wheel), records_of(ledger), CFG, wheel, START)
    assert "TEST" not in str(caught.value)


def test_an_engine_that_prints_something_else_is_refused(
    ledger: list[Match], tmp_path: Path
) -> None:
    wheel = make_wheel(tmp_path / "engine.whl", edit='print("hello")\n')
    with pytest.raises(PredictionError, match="printed something"):
        predict_candidate(engine_candidate(wheel), records_of(ledger), CFG, wheel, START)


def test_changed_parameters_run_on_the_installed_engine(ledger: list[Match]) -> None:
    plan = ParametersCandidate("parameters", "v1", CHANGE, changed_fingerprint(CHANGE), RELEASE)
    records = records_of(ledger)
    assert predict_candidate(plan, records, CFG, None, START) == expected(ledger, CHANGED_CFG)
    with pytest.raises(PredictionError, match="fingerprint"):
        predict_candidate(replace(plan, parameter_fingerprint="0" * 16), records, CFG, None, START)
    with pytest.raises(PredictionError, match="does not accept"):
        predict_candidate(
            replace(plan, parameters={"no_such_setting": 1}), records, CFG, None, START
        )


def test_code_in_this_package_reads_the_whole_ledger_and_only_its_window_counts(
    ledger: list[Match], monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[Sequence[Match], Config, Mapping[str, Any]]] = []

    def predictor(
        matches: Sequence[Match], cfg: Config, setting: Mapping[str, Any]
    ) -> list[PrequentialPrediction]:
        asked.append((matches, cfg, setting))
        found = predict(matches, cfg)
        # A singles match of the window, which no row scores.
        return [*found, replace(found[-1], match_id=match_id(50))]

    monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(predictor, {"w": 0.5}, False))
    found = predict_candidate(IN_REPO, records_of(ledger), CFG, None, START)
    assert found == expected(ledger, CFG)
    assert asked == [(ledger, CFG, {"w": 0.4})]


def test_two_predictions_of_one_match_are_refused() -> None:
    one = Prediction(match_id(1), 0.5, 0.5)
    assert by_id([one]) == {match_id(1): one}
    with pytest.raises(PredictionError, match="twice"):
        by_id([one, one])


@pytest.mark.parametrize("value", [float("nan"), -0.1, 1.1])
def test_a_value_that_is_no_share_or_probability_is_refused(value: float) -> None:
    for one in (Prediction(match_id(1), value, 0.5), Prediction(match_id(1), 0.5, value)):
        with pytest.raises(PredictionError, match="from 0 to 1"):
            by_id([one])


def test_the_private_file_gives_the_same_numbers_back(ledger: list[Match]) -> None:
    found = expected(ledger, CFG)
    found[match_id(90)] = Prediction(match_id(90), 0.1 + 0.2, 5e-324)
    data = predictions_csv(found)
    assert data.startswith(b"match_id,expected,win_probability\n")
    assert f"{match_id(90)},0.30000000000000004,5e-324\n".encode() in data
    assert parse_predictions(data) == found
    assert list(parse_predictions(data)) == list(found)
    assert parse_predictions(predictions_csv({})) == {}


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        (f"{match_id(1)},0.5,nan", "win_probability must be a number from 0 to 1"),
        (f"{match_id(1)},1.5,0.5", "expected must be a number from 0 to 1"),
        (f"{match_id(1)},0.50,0.5", "expected must be a number from 0 to 1"),
        (f"{match_id(1)},half,0.5", "expected must be a number from 0 to 1"),
        (f"{match_id(1)},0.5,0.5\n{match_id(1)},0.5,0.5", "more than once"),
        (f"{match_id(1)},0.5", "3 cells"),
    ],
)
def test_a_damaged_private_file_is_refused(row: str, reason: str) -> None:
    data = f"match_id,expected,win_probability\n{row}\n".encode()
    with pytest.raises(InputError, match=reason) as caught:
        parse_predictions(data)
    assert str(caught.value).startswith("predictions-candidate.csv: ")


def test_a_private_file_with_other_columns_is_refused() -> None:
    with pytest.raises(PredictionError, match="columns"):
        parse_predictions(b"match_id,expected\n")
