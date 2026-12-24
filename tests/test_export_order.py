# SPDX-License-Identifier: AGPL-3.0-or-later
"""The numbers of a deviation cannot decide which export gives the result.

METHOD.md, section 14: the first run on what the lock fixed is the result, and an earlier
run is a deviation. So before a result, all of a cycle's numbers come from one export.
"""

from dataclasses import replace

import pytest

from open_evaluation import OpenEvalError, score
from open_evaluation.score_sources import ScoreError
from open_evaluation.typed_json import encode
from score_repo import HISTORY, SCORE_TAG, UNREADABLE, WINDOW, ScorePlace, read_the_unreadable
from test_run_log_race import once
from test_score_deviation import change_method
from test_submitter_look import answer

WHY = "Newer code can do it."
OTHER = (*HISTORY, *WINDOW)


def refuse_unreadable(place: ScorePlace) -> None:
    """The locked code cannot read the export that is in the data folder from now on."""
    place.write_export(UNREADABLE)
    with pytest.raises(OpenEvalError, match="games"):
        place.score(submitter_check=None)


def fail_on(place: ScorePlace, unreadable: bool) -> None:
    if unreadable:
        refuse_unreadable(place)
    else:
        place.fail_locked()


def deviate(place: ScorePlace, monkeypatch: pytest.MonkeyPatch, **options: object) -> None:
    change_method(place)
    with monkeypatch.context() as patch:
        read_the_unreadable(patch)
        place.score(deviation=WHY, **options)
    place.to_tag()


def check_no_result(place: ScorePlace, **options: object) -> None:
    before = place.state()
    with pytest.raises(ScoreError, match="read another export, and a cycle keeps its first one"):
        answer(place) if not options else place.score(**options)
    assert place.state() == before
    assert SCORE_TAG not in place.remote()


@pytest.mark.parametrize("failed", [False, True])
@pytest.mark.parametrize("looked", [False, True])
def test_no_deviation_shows_numbers_once_the_locked_code_read_another_export(
    looked: bool, failed: bool, scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    refuse_unreadable(scoring)
    if looked:
        # A look for the deviation shows no number, so it leaves the locked code free.
        deviate(scoring, monkeypatch, submitter_check=None)
    scoring.write_export()
    scoring.score(submitter_check=None)
    if failed:
        scoring.fail_locked()
    scoring.write_export(UNREADABLE)
    change_method(scoring)
    before = scoring.state()
    read_the_unreadable(monkeypatch)
    for options in ({}, {"submitter_check": None}):
        with pytest.raises(ScoreError, match="of the locked code read another export"):
            scoring.score(deviation=WHY, **options)
    assert scoring.state() == before
    monkeypatch.undo()
    scoring.to_tag()
    scoring.write_export()
    assert scoring.score().record is not None


@pytest.mark.parametrize("unreadable", [True, False])
@pytest.mark.parametrize("options", [{}, {"submitter_check": None}])
def test_no_result_on_another_export_after_a_deviation(
    options: dict[str, object],
    unreadable: bool,
    scoring: ScorePlace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fail_on(scoring, unreadable)
    deviate(scoring, monkeypatch)
    scoring.write_export(OTHER)
    check_no_result(scoring, **options)


def test_a_deviation_during_the_checks_of_a_look_stops_it(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    refuse_unreadable(scoring)
    [refused] = scoring.runs().values()
    deviation = replace(
        refused,
        kind="deviation",
        refusal=None,
        reason=WHY,
        deviation_number=1,
        submitter_check="nothing-found",
        resamples=20,
    )
    scoring.write_export()
    other = once(lambda: scoring.store.add_run(1, encode(deviation)), score.changes_between)
    with monkeypatch.context() as patch, pytest.raises(OpenEvalError, match="Run score again"):
        patch.setattr(score, "changes_between", other)
        scoring.score(submitter_check=None)
    check_no_result(scoring)
    check_no_result(scoring, submitter_check=None)


def test_a_deviation_during_the_checks_of_the_locked_run_stops_it(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.fail_locked()
    failed = scoring.runs()[2]
    deviation = replace(failed, kind="deviation", reason=WHY, deviation_number=1)
    other = once(lambda: scoring.store.add_run(1, encode(deviation)), score.changes_between)
    with monkeypatch.context() as patch, pytest.raises(OpenEvalError, match="Run score again"):
        patch.setattr(score, "changes_between", other)
        answer(scoring)
    assert SCORE_TAG not in scoring.remote()
    assert [run.kind for run in scoring.runs().values()] == ["submitters", "locked", "deviation"]


def test_a_result_on_the_same_export_counts_and_names_the_deviation_before_it(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.fail_locked()
    deviate(scoring, monkeypatch)
    scored = scoring.score()
    assert scoring.remote()[SCORE_TAG] == scored.tagged
    [number] = [one for one, run in scoring.runs().items() if run.kind == "deviation"]
    text = scoring.report(scored.commit).split("### Other runs of this cycle")[1].split("\n## ")[0]
    assert f"Run {number}, 2027-04-13 13:00 UTC: a deviation run. Reason: {WHY}" in text
    assert f"Run {number} was a deviation that came before this result." in text


def test_a_result_without_a_deviation_before_it_names_none(scoring: ScorePlace) -> None:
    assert "came before this result" not in scoring.report(scoring.score().commit)
