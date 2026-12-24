# SPDX-License-Identifier: AGPL-3.0-or-later
"""The result names every run that came before it, also one that came while it was computed."""

from collections.abc import Callable

import pytest

from conftest import git
from open_evaluation import score
from open_evaluation.score_sources import ScoreError
from score_repo import SCORE_TAG, ScorePlace
from test_run_log_race import once
from test_score_deviation import change_method

WHY = "Newer code can finish."
AGAIN = "logged while this one was computed.*Nothing was pushed.*Run score again"


def other_runs(place: ScorePlace, commit: str) -> str:
    return place.report(commit).split("### Other runs of this cycle")[1].split("\n## ")[0]


def deviate(place: ScorePlace) -> Callable[[], None]:
    """A deviation from another checkout, which this test stands for with the same one."""
    change_method(place)
    changed = git(place.repo, "rev-parse", "HEAD").strip()
    place.to_tag()

    def run() -> None:
        git(place.repo, "switch", "-q", "--detach", changed)
        place.score(deviation=WHY)
        place.to_tag()

    return run


def test_a_deviation_during_the_locked_run_is_named_by_the_result(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.fail_locked()
    other = deviate(scoring)
    before = scoring.remote()
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match=AGAIN):
        patch.setattr(score, "build_cycle_data", once(other, score.build_cycle_data))
        scoring.score()
    assert scoring.remote() == before
    scored = scoring.score()
    assert scoring.remote()[SCORE_TAG] == scored.tagged
    [number] = [one for one, run in scoring.runs().items() if run.kind == "deviation"]
    text = other_runs(scoring, scored.commit)
    assert f"Run {number}, 2027-04-13 13:00 UTC: a deviation run. Reason: {WHY}" in text
    assert f"Run {number} was a deviation that came before this result." in text


# At the second moment the report is written, and only the commit and the push are left.
@pytest.mark.parametrize("moment", ["build_table", "score_record_bytes"])
def test_a_look_during_the_locked_run_is_named_too(
    moment: str, scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = scoring.remote()
    scoring.look()
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match=AGAIN):
        patch.setattr(score, moment, once(scoring.look, getattr(score, moment)))
        scoring.score()
    assert scoring.remote() == before
    scored = scoring.score()
    assert other_runs(scoring, scored.commit).count("a look at the private list") == sum(
        run.kind == "submitters" for run in scoring.runs().values()
    )


def test_of_two_locked_runs_at_once_the_later_one_gives_the_result(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = []
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match="moved on origin"):
        patch.setattr(
            score, "build_table", once(lambda: found.append(scoring.score()), score.build_table)
        )
        scoring.score()
    [scored] = found
    assert scoring.remote()[SCORE_TAG] == scored.tagged
    assert other_runs(scoring, scored.commit).count("a run on what the lock fixed") == 1
