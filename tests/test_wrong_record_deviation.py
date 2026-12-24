# SPDX-License-Identifier: AGPL-3.0-or-later
"""A deviation that a wrong lock record refuses is sent to relock, and not back to score."""

from pathlib import Path

import pytest

from lock_repo import Place
from open_evaluation.score_sources import ScoreError
from relock_repo import WRONG, build_wrong, correct, release_template
from score_repo import ScorePlace
from test_score_deviation import change_method

__all__ = ["release_template"]

RELOCK_FIRST = "lock record is wrong.*open-eval relock.*then.*without --deviation"


@pytest.mark.parametrize("submitter_check", [None, "nothing-found"])
@pytest.mark.parametrize("name", ["commit", "rule", "standard_plan_reason"])
def test_a_wrong_record_is_corrected_before_any_deviation(
    name: str,
    submitter_check: str | None,
    release_template: Place,
    tmp_path: Path,
    no_flush: None,
) -> None:
    place = build_wrong(release_template, tmp_path, {1: WRONG[name]})
    before = place.state()
    with pytest.raises(ScoreError, match=RELOCK_FIRST):
        place.score(deviation="Why.", submitter_check=submitter_check)
    assert (place.runs(), place.state()) == ({}, before)
    # That is the way out.
    correct(place)
    place.score()


def test_a_wrong_commit_is_named_from_another_commit_too(
    release_template: Place, tmp_path: Path, no_flush: None
) -> None:
    place = build_wrong(release_template, tmp_path, {1: WRONG["commit"]})
    change_method(place)
    with pytest.raises(ScoreError, match=RELOCK_FIRST):
        place.score(deviation="Why.", submitter_check=None)


def test_a_right_record_is_not_blamed(scoring: ScorePlace) -> None:
    with pytest.raises(ScoreError, match="nothing differs.*without --deviation") as at_the_tag:
        scoring.score(deviation="Why.", submitter_check=None)
    change_method(scoring)
    with pytest.raises(ScoreError, match="without --deviation") as elsewhere:
        scoring.score(deviation="Why.", submitter_check=None)
    assert "relock" not in f"{at_the_tag.value} {elsewhere.value}"
