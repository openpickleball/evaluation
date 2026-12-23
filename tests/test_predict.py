# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import replace
from datetime import timedelta

import pytest
from open_engine import (
    Config,
    GameFormat,
    Match,
    PrequentialPrediction,
    RatingFormat,
    ScoringType,
    calibrate_win_probability,
    prequential_predictions,
    replay,
)

from conftest import DAY, engine_match, match_id
from open_evaluation.predict import predict

CFG = Config.published("v1")


@pytest.fixture
def ledger() -> list[Match]:
    """A singles match, then a doubles match every second day with changing teams and scores."""
    singles = engine_match(1, a=(1,), b=(2,), rating_format=RatingFormat.SINGLES)
    teams = [((1, 2), (3, 4)), ((1, 3), (2, 4)), ((1, 4), (2, 3))]
    return [singles] + [
        engine_match(
            number,
            day=2 * number,
            a=teams[number % 3][0],
            b=teams[number % 3][1],
            games=((11, number % 7),) if number % 4 else ((3, 11),),
        )
        for number in range(2, 16)
    ]


def test_a_match_is_predicted_from_the_last_replay_and_the_matches_since(
    ledger: list[Match],
) -> None:
    # The replays run 7, 14 and 21 days after the singles match, the first match of any
    # format. Match 14 is on day 28, so day 21 is the last replay strictly before it.
    target = ledger[13]
    assert target.played_on == DAY + timedelta(days=28)
    replay_day = DAY + timedelta(days=21)
    engine = replay(
        [match for match in ledger if match.played_on <= replay_day], cfg=CFG, as_of=replay_day
    )
    for match in ledger[:13]:
        if match.played_on > replay_day:
            engine.record(match)
    expected = engine.record(target).expected_a
    [prediction] = [p for p in predict(ledger, CFG) if p.match_id == target.match_id]
    # The engine rounds a recorded result to five decimals.
    assert prediction.expected == pytest.approx(expected, abs=1e-5)


def test_the_engine_is_asked_for_its_scheduled_replays(
    ledger: list[Match], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Live ratings give these same numbers, so only the request shows which protocol ran.
    asked: dict[str, object] = {}

    def spy(matches: list[Match], **options: object) -> list[PrequentialPrediction]:
        asked.update(options)
        return prequential_predictions(matches, **options)

    monkeypatch.setattr("open_evaluation.predict.prequential_predictions", spy)
    assert predict(ledger, CFG)
    assert asked["mode"] == "scheduled"
    assert asked.get("anchor") is None


def test_a_first_match_is_predicted_even(ledger: list[Match]) -> None:
    first = predict(ledger, CFG)[0]
    assert (first.match_id, first.expected, first.win_probability) == (match_id(2), 0.5, 0.5)


def test_no_match_is_predicted_from_a_later_one(ledger: list[Match]) -> None:
    changed = [*ledger[:9], *(replace(match, games=((0, 11),)) for match in ledger[9:])]
    before = [match.match_id for match in ledger[:10]]
    expected = {p.match_id: p.expected for p in predict(ledger, CFG)}
    with_changes = {p.match_id: p.expected for p in predict(changed, CFG)}
    assert [expected.get(i) for i in before] == [with_changes.get(i) for i in before]
    assert expected != with_changes


def test_only_side_out_doubles_are_predicted(ledger: list[Match]) -> None:
    rally = GameFormat(scoring=ScoringType.RALLY)
    mixed = RatingFormat.MIXED_DOUBLES
    more = [
        engine_match(20, day=40, game_format=rally),
        engine_match(21, day=41, rating_format=mixed),
    ]
    predicted = {p.match_id for p in predict(ledger + more, CFG)}
    assert predicted == {match.match_id for match in ledger[1:]} | {match_id(21)}


def test_scoring_can_start_on_a_later_day(ledger: list[Match]) -> None:
    start = ledger[8].played_on
    everything = predict(ledger, CFG)
    assert predict(ledger, CFG, start) == [p for p in everything if p.played_on >= start]


def test_the_win_probability_is_calibrated_with_the_config(ledger: list[Match]) -> None:
    for prediction in predict(ledger, CFG):
        assert prediction.win_probability == pytest.approx(
            calibrate_win_probability(prediction.win_probability_raw, 0.476)
        )
    assert all(p.win_probability == p.win_probability_raw for p in predict(ledger, Config()))
