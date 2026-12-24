# SPDX-License-Identifier: AGPL-3.0-or-later
"""The public result fixes the candidate's predictions, which a later engine has to repeat."""

import hashlib
import json

import pytest

from conftest import git
from open_evaluation.cli import main
from open_evaluation.engine_release import EngineReleaseError
from open_evaluation.score_record import ScoreRecordError, parse_score_record, score_record_bytes
from score_repo import SCORE_TAG, ScorePlace
from test_engine_release import check_refused, evidence, evidence_template, installed
from test_score_candidate import engine_template
from test_score_record import EVIDENCE, NO_CANDIDATE, SHIPPED

__all__ = ["engine_template", "evidence", "evidence_template", "installed"]  # fixtures

FIELD = "candidate_predictions_sha256"
KEPT = "scores/cycle-01/run-2/predictions-candidate.csv"


def public(place: ScorePlace) -> dict[str, object]:
    return json.loads(git(place.origin, "show", f"{SCORE_TAG}:cycles/01/score.json"))


def test_the_public_result_names_the_candidates_predictions(evidence: ScorePlace) -> None:
    data = (evidence.records / KEPT).read_bytes()
    assert public(evidence).get(FIELD) == hashlib.sha256(data).hexdigest()


def test_the_result_of_a_cycle_without_a_candidate_names_none(scoring: ScorePlace) -> None:
    scoring.score()
    found = public(scoring)
    assert FIELD in found and found[FIELD] is None


@pytest.mark.parametrize("record", [SHIPPED, EVIDENCE, NO_CANDIDATE])
def test_the_hash_is_there_exactly_when_there_is_a_candidate(record: object) -> None:
    found = json.loads(score_record_bytes(record))
    good = None if record is NO_CANDIDATE else "a" * 64
    parse_score_record(json.dumps(found | {FIELD: good}).encode(), 2)
    wrong = ["a" * 64] if record is NO_CANDIDATE else [None, "a" * 63, "A" * 64]
    for value in wrong:
        with pytest.raises(ScoreRecordError, match=FIELD):
            parse_score_record(json.dumps(found | {FIELD: value}).encode(), 2)


@pytest.mark.usefixtures("installed")
def test_predictions_that_changed_after_the_run_are_refused(evidence: ScorePlace) -> None:
    path = evidence.records / KEPT
    first, row, rest = path.read_text().split("\n", 2)
    match, expected, _ = row.split(",")
    path.write_text("\n".join((first, f"{match},{expected},0.123", rest)))
    check_refused(evidence, EngineReleaseError, "not the predictions that the public result names")


@pytest.mark.usefixtures("installed")
def test_a_damaged_file_is_refused_without_a_match_code(
    evidence: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    path = evidence.records / KEPT
    header, row = path.read_text().splitlines()[:2]
    command = ["check-engine-release", "--repo", evidence.repo, "--records", evidence.records]
    for text in (f"{header}\n{row}\n{row}\n", f"{header}\n{row[:25]}", row, ""):
        path.write_text(text)
        assert main([*map(str, command), "--cycle", "1"]) == 2
        error = capsys.readouterr().err
        assert "not the predictions that the public result names" in error
        assert "M-TEST" not in error
