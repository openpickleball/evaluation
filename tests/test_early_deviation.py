# SPDX-License-Identifier: AGPL-3.0-or-later
"""Before a result, a deviation is only for a cycle whose locked code failed for good.

METHOD.md, section 14, allows it when a run on what the lock fixed is not possible yet or
cannot succeed. Otherwise one changed comment would show every number before the result.
"""

from collections.abc import Callable
from datetime import timedelta

import pytest

from conftest import git, match_id
from lock_repo import FakeClock
from no_parts import without_parts
from open_evaluation import OpenEvalError, score
from open_evaluation.dataset import InputError
from open_evaluation.score_sources import ScoreError
from open_evaluation.window_counts import WindowCountsError
from score_repo import DUE, HISTORY, NOW, UNREADABLE, WINDOW, ScorePlace, read_the_unreadable
from test_score_candidate import built, parameters, parameters_template
from test_score_deviation import change_method
from test_score_retry import fail_push

__all__ = ["built", "parameters", "parameters_template"]  # fixtures

NO_ATTEMPT = "no run of the locked code that failed"


def check_no_deviation(place: ScorePlace) -> None:
    """Neither a deviation nor its look at the submitters is possible."""
    change_method(place)
    before = place.state()
    for options in ({}, {"submitter_check": None}):
        with pytest.raises(ScoreError, match=NO_ATTEMPT):
            place.score(deviation="Why.", **options)
    assert place.state() == before


def deviation(place: ScorePlace) -> str:
    """The status part of the report of a deviation on another method."""
    change_method(place)
    place.score(deviation="Why.", submitter_check=None)
    scored = place.score(deviation="Why.")
    text = place.report(scored.commit, folder="cycles/01/deviation-1")
    assert "No locked result of this cycle exists." in text
    return text.split("##")[0]


def test_a_changed_commit_alone_allows_no_deviation(scoring: ScorePlace) -> None:
    scoring.score(submitter_check=None)
    check_no_deviation(scoring)


def test_a_locked_run_that_ended_without_a_report_allows_one(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object, **options: object) -> None:
        raise KeyError(match_id(101))

    scoring.score(submitter_check=None)
    with monkeypatch.context() as patch, pytest.raises(KeyError):
        patch.setattr(score, "build_table", fail)
        scoring.score()
    text = deviation(scoring)
    assert "The locked code was tried first, in run 2 at 2027-04-13 13:00 UTC" in text
    assert "an error of the kind `KeyError`" in text
    # The message of the error held a code.
    assert "M-TEST" not in text


def test_a_run_whose_report_was_only_not_pushed_allows_none(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.score(submitter_check=None)
    scoring.fail_locked()
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match="does not show"):
        fail_push(patch, push=False, ask=True)
        scoring.score()
    # The locked code got past its first failure, so it only has to be repeated.
    check_no_deviation(scoring)


@pytest.mark.parametrize("stop", [KeyboardInterrupt, SystemExit])
def test_a_run_that_somebody_stopped_allows_none(
    stop: type[BaseException], scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def end(*args: object, **options: object) -> None:
        raise stop

    scoring.score(submitter_check=None)
    with monkeypatch.context() as patch, pytest.raises(stop):
        patch.setattr(score, "build_table", end)
        scoring.score()
    assert [run.kind for run in scoring.runs().values()] == ["submitters", "locked"]
    check_no_deviation(scoring)
    scoring.to_tag()
    assert scoring.score().record is not None


def test_a_run_that_left_no_error_allows_none(scoring: ScorePlace) -> None:
    scoring.score(submitter_check=None)
    scoring.fail_locked()
    # A run that the system killed has no time to write this.
    [failure] = (scoring.records / "scores").rglob("failure.txt")
    failure.unlink()
    check_no_deviation(scoring)


def test_a_failed_run_on_another_export_allows_none(scoring: ScorePlace) -> None:
    scoring.fail_locked()
    scoring.write_export((*HISTORY, *WINDOW))
    check_no_deviation(scoring)


def test_an_export_that_the_locked_code_cannot_read_allows_one(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.write_export(UNREADABLE)
    with pytest.raises(InputError, match="games"):
        scoring.score(submitter_check=None)
    [run] = scoring.runs().values()
    assert (run.kind, run.refusal, run.reason) == ("refused", "unreadable-export", None)
    read_the_unreadable(monkeypatch)
    text = deviation(scoring)
    assert f"in run 1 at 2027-04-13 13:00 UTC on the data version `{run.data_version}`" in text
    assert "The locked code refused, because it cannot read the export." in text


def test_a_good_export_after_an_unreadable_one_allows_none(scoring: ScorePlace) -> None:
    scoring.write_export(UNREADABLE)
    with pytest.raises(InputError):
        scoring.score(submitter_check=None)
    scoring.write_export()
    check_no_deviation(scoring)
    scoring.to_tag()
    assert scoring.score().record is not None


def test_counts_in_a_form_that_the_locked_code_does_not_know_are_logged(
    scoring: ScorePlace,
) -> None:
    scoring.write_export(format=2)
    with pytest.raises(WindowCountsError, match="format"):
        scoring.score(submitter_check=None)
    assert [run.refusal for run in scoring.runs().values()] == ["unreadable-export"]


def test_an_export_that_nobody_can_read_does_not_bind_the_cycle(scoring: ScorePlace) -> None:
    scoring.write_export(UNREADABLE)
    with pytest.raises(InputError):
        scoring.score(submitter_check=None)
    scoring.write_export()
    scoring.score(submitter_check=None)
    text = scoring.report(scoring.score().commit)
    assert "a run on what the lock fixed that was refused before it computed anything" in text


@pytest.mark.usefixtures("no_flush")
@without_parts
def test_a_report_that_the_locked_code_cannot_make_allows_one(parameters: ScorePlace) -> None:
    with pytest.raises(ScoreError, match="cannot make these parts"):
        parameters.score(submitter_check=None)
    [run] = parameters.runs().values()
    assert (run.kind, run.refusal) == ("refused", "missing-parts")
    text = deviation(parameters)
    assert "because it cannot make every part of the report that the plan needs" in text


@pytest.mark.usefixtures("built")
def test_only_the_locked_code_says_which_parts_it_lacks(
    parameters: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The code that stands for the locked one here makes every part, and newer code does not.
    monkeypatch.setattr(score, "missing", lambda rule: ())
    parameters.score(submitter_check=None)
    change_method(parameters)
    monkeypatch.setattr(score, "missing", lambda rule: ("segments",))
    before = parameters.state()
    with pytest.raises(ScoreError, match="this is not what the lock"):
        parameters.score()
    with pytest.raises(ScoreError, match=NO_ATTEMPT):
        parameters.score(deviation="Why.")
    assert parameters.state() == before


def lose_counts(place: ScorePlace) -> None:
    (place.data / "window_counts.json").unlink()


def mix_up_files(place: ScorePlace) -> None:
    path = place.data / "matches.csv"
    path.write_text(path.read_text().replace("11-5", "x"))


def cut_off_counts(place: ScorePlace) -> None:
    path = place.data / "window_counts.json"
    path.write_bytes(path.read_bytes()[:100])


def another_format_of_other_files(place: ScorePlace) -> None:
    place.write_export(format=2, matches_sha256="0" * 64)


def another_format_of_another_window(place: ScorePlace) -> None:
    place.write_export(format=2, stopping_date="2027-03-11")


def another_format_too_early(place: ScorePlace) -> None:
    place.write_export(format=2, exported_at=DUE - timedelta(hours=1))


def export_too_early(place: ScorePlace) -> None:
    place.write_export(UNREADABLE, exported_at=DUE - timedelta(hours=1))


def dispute_too_much(place: ScorePlace) -> None:
    place.write_export(disputed_window_chains=[{"state": "disputed", "chains": 5}])


MISTAKES = (
    lose_counts,
    mix_up_files,
    cut_off_counts,
    another_format_of_other_files,
    another_format_of_another_window,
    another_format_too_early,
    export_too_early,
    dispute_too_much,
)


@pytest.mark.parametrize("mistake", MISTAKES)
def test_a_mistake_that_can_be_corrected_is_not_logged(
    mistake: Callable[[ScorePlace], None], scoring: ScorePlace
) -> None:
    mistake(scoring)
    before = scoring.state()
    with pytest.raises(OpenEvalError):
        scoring.score(submitter_check=None)
    assert scoring.state() == before


@pytest.mark.parametrize("mistake", MISTAKES)
def test_missing_parts_are_not_logged_with_such_an_export(
    mistake: Callable[[ScorePlace], None], parameters: ScorePlace
) -> None:
    mistake(parameters)
    before = parameters.state()
    with pytest.raises(OpenEvalError):
        parameters.score(submitter_check=None)
    assert parameters.state() == before


def test_a_score_before_its_time_is_not_logged(scoring: ScorePlace) -> None:
    scoring.write_export(UNREADABLE)
    before = scoring.state()
    with pytest.raises(ScoreError, match="can be scored from"):
        scoring.score(clock=FakeClock(NOW - timedelta(days=2)))
    assert scoring.state() == before
    git(scoring.repo, "commit", "-q", "--allow-empty", "-m", "Nothing")
    with pytest.raises(ScoreError, match="this is not what the lock"):
        scoring.score()
    assert scoring.runs() == {}
