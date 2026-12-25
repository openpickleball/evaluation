# SPDX-License-Identifier: AGPL-3.0-or-later
"""The parts of a score.json that must agree with each other."""

from dataclasses import replace
from typing import Any

import pytest

from open_evaluation.score_record import (
    Bound,
    ScoreRecord,
    ScoreRecordError,
    parse_score_record,
    score_record_bytes,
)
from open_evaluation.typed_json import encode
from test_score_record import EVIDENCE, LOCKED, NO_CANDIDATE, PASSING, SHIPPED

GAIN, NON_INFERIORITY, CAPS = PASSING


def refuse(record: ScoreRecord, message: str) -> None:
    """The record is neither written nor read."""
    with pytest.raises(ScoreRecordError, match=message):
        score_record_bytes(record)
    with pytest.raises(ScoreRecordError, match=message):
        parse_score_record(encode(record), record.cycle)


# Each still clears both bars, so only the comparison can find it.
@pytest.mark.parametrize("change", [{"estimate": 0.005}, {"low": 0.002}, {"high": 0.008}])
def test_the_two_criteria_have_the_same_brier_interval(change: dict[str, float]) -> None:
    other = replace(NON_INFERIORITY, brier=replace(NON_INFERIORITY.brier, **change))
    refuse(replace(SHIPPED, criteria=(GAIN, other, CAPS)), "same Brier interval")


def test_one_criterion_alone_cannot_lack_the_brier_interval() -> None:
    # The gain follows from the log loss, so each criterion is right by itself.
    gain = replace(GAIN, brier=None, log_loss=Bound(0.0, 0.004, 0.001, 0.007))
    refuse(replace(SHIPPED, criteria=(gain, NON_INFERIORITY, CAPS)), "same Brier interval")
    no_interval = replace(NON_INFERIORITY, passed=False, brier=None)
    failing = replace(SHIPPED, outcome="does_not_ship", ship=None)
    refuse(replace(failing, criteria=(GAIN, no_interval, CAPS)), "same Brier interval")
    neither = replace(failing, criteria=(gain, no_interval, CAPS))
    assert parse_score_record(score_record_bytes(neither), 2) == neither


def test_the_locked_release_cannot_ship() -> None:
    refuse(replace(SHIPPED, ship=LOCKED), "ship must be another release")
    # The name of a parameter set changes no prediction.
    refuse(replace(SHIPPED, ship=replace(LOCKED, parameter_set="v2")), "ship must be another")
    changed = replace(SHIPPED, ship=replace(LOCKED, parameter_fingerprint="9" * 16))
    assert parse_score_record(score_record_bytes(changed), 2) == changed


@pytest.mark.parametrize(
    "criteria",
    [
        PASSING,
        (
            replace(GAIN, brier=None, log_loss=Bound(0.0, 0.004, 0.001, 0.007)),
            replace(NON_INFERIORITY, passed=False, brier=None),
            CAPS,
        ),
    ],
)
def test_no_scored_match_gives_no_interval(criteria: tuple[Any, ...]) -> None:
    failed = any(criterion.passed is False for criterion in criteria)
    outcome = "does_not_ship" if failed else "evidence"
    record = replace(EVIDENCE, scored_matches=0, criteria=criteria, outcome=outcome)
    refuse(record, "scored_matches")


def test_a_cycle_without_a_scored_match_still_has_a_record() -> None:
    without = replace(NO_CANDIDATE, scored_matches=0, files={"report.md": "a" * 64})
    for record in (without, replace(without, outcome="too_few_matches")):
        assert parse_score_record(score_record_bytes(record), 2) == record


@pytest.mark.parametrize("files", [{}, {"rows.csv": "8" * 64}])
def test_a_record_names_its_report(files: dict[str, str]) -> None:
    refuse(replace(SHIPPED, files=files), "files must name report.md")
