# SPDX-License-Identifier: AGPL-3.0-or-later
"""The list of other runs says of a locked run how it ended, when it made no report."""

from dataclasses import replace

import pytest

from notes_repo import items
from open_evaluation import OpenEvalError, score
from open_evaluation.cycle_result import CycleResult
from open_evaluation.deviations import Ended, OtherRun
from open_evaluation.score_sources import ScoreError
from report_data import DUE, result_of
from score_repo import SCORE_TAG, UNREADABLE, ScorePlace
from test_cycle_report import report
from test_log_before_push import other_runs
from test_run_log_race import once
from test_score_deviation import change_method
from test_score_retry import Stopped, fail_push, stop

LOCKED = "a run on what the lock fixed"
FAILED = f"{LOCKED} that failed with an error of the kind `ValueError`"
NOTHING = f"{LOCKED} that had no report and no recorded error when this run started"


@pytest.mark.parametrize(
    ("ended", "words"), [(None, LOCKED), (Ended("ValueError"), FAILED), (Ended(None), NOTHING)]
)
def test_the_words_for_each_end(ended: Ended | None, words: str) -> None:
    result: CycleResult = result_of()
    run = OtherRun(3, DUE, "locked", None, ended)
    text = report(replace(result, deviations=replace(result.deviations, other_runs=(run,))))
    [item] = items(text.split("### Other runs of this cycle")[1].split("\n## ")[0])
    assert item == f"Run 3, {DUE:%Y-%m-%d %H:%M} UTC: {words}"


def listed(place: ScorePlace) -> dict[int, str]:
    """The kind of each run that the report of a score names, by its number."""
    found = {}
    for item in items(other_runs(place, place.score().commit)):
        run, _, kind = item.partition(" UTC: ")
        found[int(run.split(",")[0].removeprefix("Run "))] = kind
    return found


def test_each_locked_run_is_named_with_its_end(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.look()
    scoring.fail_locked()
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        patch.setattr(score, "build_table", stop)
        scoring.score()
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match="does not show"):
        fail_push(patch, push=False, ask=True)
        scoring.score()
    assert listed(scoring) == {
        1: "a look at the private list of matches per submitter, which computes no result",
        2: FAILED,
        3: NOTHING,
        4: LOCKED,
    }


def test_a_run_that_failed_after_its_report_is_one_that_failed(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*args: object) -> None:
        raise OSError("the disk is full")

    scoring.look()
    with monkeypatch.context() as patch, pytest.raises(OSError, match="full"):
        patch.setattr("open_evaluation.records.Records.flush_run", full)
        scoring.score()
    assert (scoring.store.run_folder(1, 2) / "report/report.md").exists()
    assert listed(scoring)[2] == f"{LOCKED} that failed with an error of the kind `OSError`"


@pytest.mark.parametrize("text", ["", "x` **bold**", "Value Error", "Fehlerä"])
def test_a_kind_that_no_error_has_is_refused(text: str, scoring: ScorePlace) -> None:
    scoring.look()
    scoring.fail_locked()
    (scoring.store.run_folder(1, 2) / "failure.txt").write_text(text)
    before = scoring.state()
    with pytest.raises(ScoreError) as error:
        scoring.score()
    path = scoring.records / "scores/cycle-01/run-2/failure.txt"
    assert str(error.value) == (
        f"{path} has to hold the kind of the error that ended run 2 of cycle 1, such as "
        "ValueError, and nothing else. When nobody knows the cause, remove the file by hand"
    )
    assert scoring.state() == before
    path.unlink()
    assert listed(scoring)[2] == NOTHING


def test_only_a_locked_run_is_told_with_its_end(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A deviation that was stopped, a refused run and a look have no report either."""
    scoring.write_export(UNREADABLE)
    with pytest.raises(OpenEvalError):
        scoring.score(submitter_check=None)
    scoring.write_export()
    scoring.score()
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        patch.setattr(score, "build_table", stop)
        scoring.score(deviation="Why.")
    scored = scoring.score(deviation="Again.")
    text = scoring.report(scored.commit, folder="cycles/01/deviation-2")
    found = items(text.split("### Other runs of this cycle")[1].split("\n## ")[0])
    assert [one.partition(" UTC: ")[2] for one in found] == [
        f"{LOCKED} that was refused before it computed anything",
        "a look at the private list of matches per submitter, which computes no result",
        LOCKED,
        "a deviation run. Reason: Why.",
    ]


@pytest.mark.parametrize("there", [(), ("report/report.md",)], ids=["nothing", "report"])
def test_a_deviation_that_ends_meanwhile_stops_the_push(
    there: tuple[str, ...], scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither run could compare its matches with the other's, and so neither report warns."""
    scoring.fail_locked()
    change_method(scoring)
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        patch.setattr(score, "build_table", stop)
        scoring.score(deviation="Why.")
    scoring.to_tag()
    number = max(scoring.runs())
    files = ("report/report.md", "published-sets.json")
    for name in there:
        scoring.store.write_run_file(1, number, name, b"{}")

    def end() -> None:
        name = next(one for one in files if one not in there)
        scoring.store.write_run_file(1, number, name, b"{}")

    before = scoring.remote()
    with (
        monkeypatch.context() as patch,
        pytest.raises(
            ScoreError, match="run of cycle 1 ended while.*Nothing was pushed.*Run score again"
        ),
    ):
        patch.setattr(score, "score_record_bytes", once(end, score.score_record_bytes))
        scoring.score()
    assert scoring.remote() == before
    assert "**Privacy warning.**" in scoring.report(scoring.score().commit)


def test_a_run_that_ends_while_the_score_computes_stops_the_push(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Else the report would say that the other run has no recorded error, and it has one."""
    scoring.look()
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        patch.setattr(score, "build_table", stop)
        scoring.score()

    def end() -> None:
        scoring.store.write_run_file(1, 2, "failure.txt", b"ValueError")

    before = scoring.remote()
    with (
        monkeypatch.context() as patch,
        pytest.raises(
            ScoreError, match="run of cycle 1 ended while.*Nothing was pushed.*Run score again"
        ),
    ):
        patch.setattr(score, "score_record_bytes", once(end, score.score_record_bytes))
        scoring.score()
    assert scoring.remote() == before
    assert listed(scoring)[2] == FAILED
    assert SCORE_TAG in scoring.remote()
