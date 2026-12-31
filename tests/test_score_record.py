# SPDX-License-Identifier: AGPL-3.0-or-later
"""The public record of a locked run, score.json."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Any, get_args

import pytest

from open_evaluation.criteria import decide
from open_evaluation.intervals import Interval
from open_evaluation.rating_gap import Outcome
from open_evaluation.release import Release
from open_evaluation.score_record import (
    Bound,
    RatingGap,
    ScoredCriterion,
    ScoreRecord,
    ScoreRecordError,
    parse_score_record,
    score_record_bytes,
    scored_criteria,
)
from open_evaluation.typed_json import encode

LOCKED = Release("1.0.0", "1" * 64, "v1", "2" * 16)
SHIP = Release("1.1.0", "3" * 64, "v2", "4" * 16)
ABOVE = Interval(estimate=0.004, low=0.001, high=0.007)
BELOW = Interval(estimate=0.001, low=-0.002, high=0.004)
PASSING = (
    ScoredCriterion(
        "gain", True, Bound(0.0, 0.004, 0.001, 0.007), Bound(0.0, 0.001, -0.002, 0.004)
    ),
    ScoredCriterion("non_inferiority", True, Bound(-0.005, 0.004, 0.001, 0.007), None),
    ScoredCriterion("change_caps", None, None, None),
)
SHIPPED = ScoreRecord(
    format=1,
    cycle=2,
    lock_commit="5" * 40,
    decided_at=datetime(2027, 6, 1, 12, 30, 15, tzinfo=UTC),
    data_version="6" * 12,
    matches_sha256="6" * 64,
    scored_matches=400,
    candidate_predictions_sha256="9" * 64,
    criteria=PASSING,
    outcome="ships",
    locked_release=LOCKED,
    ship=SHIP,
    files={"report.md": "7" * 64, "rows.csv": "8" * 64},
)
NO_CANDIDATE = replace(
    SHIPPED, candidate_predictions_sha256=None, criteria=(), outcome="no_candidate", ship=None
)
FAILING = replace(
    SHIPPED,
    criteria=(
        ScoredCriterion("non_inferiority", False, None, None),
        ScoredCriterion("stated_reason", True, None, None),
    ),
    outcome="does_not_ship",
    ship=None,
)
EVIDENCE = replace(SHIPPED, outcome="evidence", ship=None)
SUPERSEDED = replace(SHIPPED, outcome="superseded", ship=None)


WITH_GAP = replace(NO_CANDIDATE, rating_gap="above the range")


@pytest.mark.parametrize("record", [SHIPPED, NO_CANDIDATE, FAILING, EVIDENCE, SUPERSEDED, WITH_GAP])
def test_a_record_is_read_back_the_same(record: ScoreRecord) -> None:
    data = score_record_bytes(record)
    assert parse_score_record(data, 2) == record
    assert score_record_bytes(parse_score_record(data, 2)) == data


def test_the_file_shows_each_field_by_its_name() -> None:
    found = json.loads(score_record_bytes(SHIPPED))
    assert found["format"] == 1
    assert found["decided_at"] == "2027-06-01T12:30:15+00:00"
    assert found["criteria"][1] == {
        "name": "non_inferiority",
        "passed": True,
        "brier": {"bar": -0.005, "estimate": 0.004, "low": 0.001, "high": 0.007},
        "log_loss": None,
    }
    assert found["ship"] == {
        "engine_version": "1.1.0",
        "wheel_sha256": "3" * 64,
        "parameter_set": "v2",
        "parameter_fingerprint": "4" * 16,
    }
    assert json.loads(score_record_bytes(NO_CANDIDATE))["ship"] is None


def test_the_numbers_of_a_decision_go_with_the_criteria_that_used_them() -> None:
    given = {"reason": "Why", "ships_directly": True, "still_current": True}
    decision = decide(rule="parameter-set", brier=ABOVE, log_loss=BELOW, caps="none", **given)
    assert scored_criteria(decision.criteria, ABOVE, BELOW) == PASSING
    decision = decide(rule="feature", brier=None, log_loss=BELOW, caps=None, **given)
    # The reason is text from outside, so the record has only that there is one.
    assert scored_criteria(decision.criteria, None, BELOW) == FAILING.criteria
    assert scored_criteria((), None, None) == ()


def gain(passed: bool | None, low: float) -> ScoredCriterion:
    return ScoredCriterion("gain", passed, Bound(0.0, 0.004, low, 0.007), None)


@pytest.mark.parametrize(
    ("record", "changes", "message"),
    [
        (SHIPPED, {"format": 2}, "format must be 1"),
        (SHIPPED, {"cycle": 0}, "cycle"),
        (SHIPPED, {"ship": None}, "ship"),
        (NO_CANDIDATE, {"ship": SHIP}, "ship"),
        (FAILING, {"ship": SHIP}, "ship"),
        (EVIDENCE, {"ship": SHIP}, "ship"),
        (SUPERSEDED, {"ship": SHIP}, "ship"),
        # The outcome does not follow from the criteria.
        (SHIPPED, {"criteria": FAILING.criteria}, "outcome"),
        (SHIPPED, {"criteria": ()}, "outcome"),
        (EVIDENCE, {"criteria": FAILING.criteria}, "outcome"),
        (SUPERSEDED, {"criteria": FAILING.criteria}, "outcome"),
        (NO_CANDIDATE, {"criteria": PASSING}, "outcome"),
        (FAILING, {"criteria": PASSING}, "outcome"),
        (FAILING, {"criteria": ()}, "outcome"),
        # The criteria are not those of one rule.
        (SHIPPED, {"criteria": PASSING[1:]}, "criteria"),
        (SHIPPED, {"criteria": PASSING[::-1]}, "criteria"),
        (SHIPPED, {"criteria": (*PASSING, PASSING[2])}, "criteria"),
        # A criterion does not follow from its numbers.
        (SHIPPED, {"criteria": (gain(True, 0.0), *PASSING[1:])}, "gain"),
        (SHIPPED, {"criteria": (gain(None, 0.001), *PASSING[1:])}, "gain"),
        (
            replace(FAILING, criteria=PASSING),
            {"criteria": (gain(False, 0.001), *PASSING[1:])},
            "gain",
        ),
        (
            SHIPPED,
            {"criteria": (PASSING[0], replace(PASSING[1], brier=None), PASSING[2])},
            "non_inferiority",
        ),
        (
            SHIPPED,
            {"criteria": (PASSING[0], replace(PASSING[1], log_loss=PASSING[0].brier), PASSING[2])},
            "non_inferiority",
        ),
        (
            SHIPPED,
            {"criteria": (*PASSING[:2], replace(PASSING[2], brier=PASSING[0].brier))},
            "change_caps",
        ),
        # Another bar than the method's.
        (
            SHIPPED,
            {
                "criteria": (
                    PASSING[0],
                    replace(PASSING[1], brier=Bound(-0.01, 0.004, 0.001, 0.007)),
                    PASSING[2],
                )
            },
            "bar",
        ),
        (
            SHIPPED,
            {
                "criteria": (
                    replace(PASSING[0], brier=Bound(0.0, 0.004, 0.007, 0.001)),
                    *PASSING[1:],
                )
            },
            "low",
        ),
        (
            FAILING,
            {
                "criteria": (
                    FAILING.criteria[0],
                    ScoredCriterion("stated_reason", None, None, None),
                )
            },
            "stated_reason",
        ),
        (SHIPPED, {"lock_commit": "5" * 39}, "lock_commit"),
        (SHIPPED, {"lock_commit": "main"}, "lock_commit"),
        (SHIPPED, {"data_version": "9" * 12}, "data_version"),
        (SHIPPED, {"data_version": "6" * 11}, "data_version"),
        (SHIPPED, {"matches_sha256": "6" * 63}, "matches_sha256"),
        (SHIPPED, {"matches_sha256": "6" * 64 + "\n"}, "matches_sha256"),
        (SHIPPED, {"scored_matches": -1}, "scored_matches"),
        (SHIPPED, {"decided_at": SHIPPED.decided_at.replace(microsecond=1)}, "decided_at"),
        (
            SHIPPED,
            {"decided_at": SHIPPED.decided_at.astimezone(timezone(timedelta(hours=2)))},
            "decided_at",
        ),
        (SHIPPED, {"ship": replace(SHIP, wheel_sha256="A" * 64)}, "ship.wheel_sha256"),
        (SHIPPED, {"ship": replace(SHIP, parameter_fingerprint="4")}, "ship.parameter_fingerprint"),
        (SHIPPED, {"ship": replace(SHIP, engine_version="")}, "ship.engine_version"),
        (
            SHIPPED,
            {"locked_release": replace(LOCKED, parameter_set="see [this](x)")},
            "locked_release.parameter_set",
        ),
        (WITH_GAP, {"scored_matches": 19, "files": {"report.md": "7" * 64}}, "rating_gap"),
        (WITH_GAP, {"nearly_all_even": True, "files": {"report.md": "7" * 64}}, "rating_gap"),
        (WITH_GAP, {"rating_gap": "above"}, "rating_gap"),
        (SHIPPED, {"files": {"report.md": "7" * 63}}, "files"),
        (SHIPPED, {"files": {"report.md": 7}}, "files"),
        (SHIPPED, {"files": {"../report.md": "7" * 64}}, "files"),
        (SHIPPED, {"files": {"a note\n": "7" * 64}}, "files"),
        (SHIPPED, {"files": {"score.json": "7" * 64}}, "files"),
    ],
)
def test_a_record_that_disagrees_with_itself_is_neither_written_nor_read(
    record: ScoreRecord, changes: dict[str, Any], message: str
) -> None:
    broken = replace(record, **changes)
    with pytest.raises(ScoreRecordError, match=message):
        score_record_bytes(broken)
    with pytest.raises(ScoreRecordError, match=message):
        parse_score_record(encode(broken), 2)


def test_the_words_for_a_rating_gap_are_those_of_the_rule() -> None:
    """typed_json reads no enum, so the record has the words themselves."""
    assert get_args(RatingGap) == tuple(one.value for one in Outcome)


def test_a_record_without_the_comparison_does_not_name_it() -> None:
    assert "rating_gap" not in json.loads(score_record_bytes(SHIPPED))
    assert json.loads(score_record_bytes(WITH_GAP))["rating_gap"] == "above the range"
    null = json.loads(score_record_bytes(SHIPPED)) | {"rating_gap": None}
    with pytest.raises(ScoreRecordError, match="rating_gap must be left out"):
        parse_score_record(json.dumps(null).encode(), 2)


def test_a_record_of_another_cycle_is_refused() -> None:
    with pytest.raises(ScoreRecordError, match="cycle must be 3, and it is 2"):
        parse_score_record(score_record_bytes(SHIPPED), 3)


@pytest.mark.parametrize("change", [{"extra": 1}, {"outcome": "wins"}, {"format": "1"}])
def test_a_file_of_another_form_is_refused(change: dict[str, object]) -> None:
    found = json.loads(score_record_bytes(SHIPPED)) | change
    with pytest.raises(ScoreRecordError, match="score.json"):
        parse_score_record(json.dumps(found).encode(), 2)


def test_a_number_that_json_cannot_hold_is_refused() -> None:
    criteria = (replace(PASSING[0], log_loss=Bound(0.0, 0.0, -1.0, float("inf"))), *PASSING[1:])
    with pytest.raises(ScoreRecordError, match="JSON"):
        score_record_bytes(replace(SHIPPED, criteria=criteria))
