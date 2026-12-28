# SPDX-License-Identifier: AGPL-3.0-or-later
"""A candidate that few of the scored matches could test is not tested (METHOD.md, section 7)."""

import json
import random
from collections.abc import Collection, Iterator
from dataclasses import replace

import pytest

from few_matches import Publisher, few_cycle, make_parts, part, plan, predictions
from open_evaluation import intervals, score
from open_evaluation.cycle_data import CycleData
from open_evaluation.engine_release import EngineReleaseError, check_can_follow
from open_evaluation.score_record import ScoreRecordError, parse_score_record
from score_repo import ScorePlace, copy_scoring
from test_score_candidate import (
    built,
    engine,
    engine_template,
    parameters,
    parameters_template,
    published,
    wheel_of,
)

__all__ = [
    "built",
    "engine",
    "engine_template",
    "parameters",
    "parameters_template",
    "published",
    "wheel_of",
]

FEW_BY_BOTH = (
    "Fewer than 20 of the scored matches were predicted by both the candidate and the locked "
    "release, so the candidate was not tested. It does not ship and can be tested again in a "
    "later cycle."
)


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("untested")))


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


@pytest.mark.parametrize("scored", [40, 60])
@pytest.mark.parametrize("both", [0, 1, 2, 19, 20, 21])
def test_twenty_matches_that_both_predicted_test_a_candidate(
    both: int, scored: int, publisher: Publisher
) -> None:
    found = publisher(few_cycle(scored, candidate=range(both, scored)), ship=object())
    decision = found.result.decision
    if both >= 20:
        assert len(decision.criteria) == 3
        assert decision.outcome in ("ships", "does_not_ship")
        assert FEW_BY_BOTH not in found.text and "change_caps.csv" in found.files
        return
    assert (decision.outcome, decision.criteria) == ("too_few_matches", ())
    assert decision.outcome_sentence == FEW_BY_BOTH
    assert f"**{FEW_BY_BOTH}**" in part(found.text, "Criteria")
    # Nothing is said of a criterion or a cap, and the rest of the report stays.
    assert "change_caps.csv" not in found.files and "Invented change_caps" not in found.text
    assert {"rating_shifts.csv", "segments.csv", "rows.csv", "reliability.svg"} < set(found.files)
    for word in ("The data show", "The data did not show", "change caps", "still judged"):
        assert word not in found.text
    section = part(found.text, "The candidate against the locked release")
    assert f"Scored matches that both predicted: {both}" in section


def test_each_side_can_predict_more_than_both(publisher: Publisher) -> None:
    """The candidate also predicted matches of the window that the locked release declined."""
    data = few_cycle(60, candidate=range(19, 60))
    left_out = {match.match_id for match in data.scored[40:]}
    data = replace(
        data,
        scored=data.scored[:40],
        locked={key: one for key, one in data.locked.items() if key not in left_out},
        candidate=data.candidate | predictions(data.scored[40:], random.Random(2)),
    )
    window = {match.match_id for match in data.window}
    assert len(window & data.locked.keys()) == 40 and len(window & data.candidate.keys()) == 39
    found = publisher(data)
    assert found.result.decision.outcome == "too_few_matches"
    assert FEW_BY_BOTH in found.text


def test_the_reason_of_a_feature_is_still_given(publisher: Publisher) -> None:
    data = replace(few_cycle(60, candidate=range(5, 60)), plan=plan("feature"))
    text = publisher(data).text
    assert "It is \\| faster." in text and FEW_BY_BOTH in text


def test_a_deviation_does_not_say_that_it_was_tested(publisher: Publisher) -> None:
    data = few_cycle(60, candidate=range(5, 60))
    text = publisher(data, deviation=True).text
    assert "tested a change" not in text and "Its numbers are withheld" in text
    data = few_cycle(60, candidate=range(20, 60))
    assert "tested a change" in publisher(data, deviation=True).text


@pytest.mark.parametrize("deviation", [False, True])
def test_other_predictions_of_an_untested_candidate_change_no_byte(
    deviation: bool, publisher: Publisher
) -> None:
    data = few_cycle(60, candidate=range(10, 60))
    kept = [match for match in data.window if match.match_id in data.candidate]
    others = replace(data, candidate=predictions(kept, random.Random(9)))
    first, second = (publisher(one, deviation=deviation) for one in (data, others))
    assert first.files == second.files


def score_with_few(place: ScorePlace, predicted: int, **options: object) -> str:
    """Score with a candidate that predicted only so many matches, and give the commit."""
    real = score.build_cycle_data

    def fewer(*args: object, **given: object) -> CycleData:
        data = real(*args, **given)
        gone = {match.match_id for match in data.scored[predicted:]}
        return replace(
            data, candidate={key: one for key, one in data.candidate.items() if key not in gone}
        )

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(score, "build_cycle_data", fewer)
        return place.score(**options).commit


@pytest.mark.parametrize("place", ["parameters", "engine"])
def test_an_untested_candidate_neither_ships_nor_is_evidence(
    place: str, request: pytest.FixtureRequest
) -> None:
    found: ScorePlace = request.getfixturevalue(place)
    options = {}
    if place == "engine":
        wheel = wheel_of(found)
        options = {"candidate_wheel": wheel, "index": published(wheel)}
    commit = score_with_few(found, 2, **options)
    record = found.public_record()
    assert record.scored_matches >= 20
    assert (record.outcome, record.criteria, record.ship) == ("too_few_matches", (), None)
    assert record.candidate_predictions_sha256 is None and not record.numbers_withheld
    assert set(record.files) > {"report.md", "rows.csv"} and "change_caps.csv" not in record.files
    text = found.report(commit)
    assert f"**{FEW_BY_BOTH}**" in text
    # No engine release can follow from it.
    current = record.locked_release
    scored = type("Scored", (), {"record": record})()
    with pytest.raises(EngineReleaseError, match="is too_few_matches"):
        check_can_follow(current, scored, current)


def test_a_record_that_contradicts_itself_is_refused(
    parameters: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The matches of this cycle are on fewer than 30 dates, which would hide the ends.
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 4)
    tested = json.loads(parameters.report(parameters.score().commit, "score.json"))
    assert tested["criteria"]
    untested = tested | {
        "criteria": [],
        "outcome": "too_few_matches",
        "candidate_predictions_sha256": None,
        "ship": None,
    }
    assert parse_score_record(json.dumps(untested).encode(), 1).outcome == "too_few_matches"
    wrong: Collection[tuple[dict[str, object], dict[str, object], str]] = (
        (tested, {"outcome": "too_few_matches", "ship": None}, "outcome must be"),
        (untested, {"criteria": tested["criteria"]}, "outcome must be"),
        (untested, {"outcome": "evidence"}, "outcome must be"),
        (untested, {"outcome": "ships", "ship": tested["locked_release"]}, "outcome must be"),
        (untested, {"ship": tested["locked_release"]}, "ship must be null"),
        (untested, {"numbers_withheld": True}, "numbers_withheld must be"),
        (tested, {"scored_matches": 19}, "criteria"),
        (untested, {"scored_matches": 19}, "files must name only report.md"),
    )
    for fields, changes, message in wrong:
        with pytest.raises(ScoreRecordError, match=message):
            parse_score_record(json.dumps(fields | changes).encode(), 1)
