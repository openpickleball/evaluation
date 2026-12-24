# SPDX-License-Identifier: AGPL-3.0-or-later
"""A score that was interrupted, or whose push failed: origin decides what is public."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FakeClock
from open_evaluation import score
from open_evaluation.paths import GitError
from open_evaluation.score_record import ScoreRecord
from open_evaluation.score_sources import ScoreError
from score_repo import BRANCH, MAIN, NOW, SCORE_TAG, ScorePlace
from test_releases import SHIPPED
from test_releases import score as publish_score


class Stopped(BaseException):
    """Stands for a killed process: nothing in the package catches it."""


def stop(*args: object, **options: object) -> None:
    raise Stopped


def fail_push(monkeypatch: pytest.MonkeyPatch, *, push: bool, ask: bool) -> None:
    """Make git push report a failure, after it worked when push is set.

    With ask unset, the remote cannot be asked from then on.
    """
    real, real_refs = score.git, score.remote_refs
    failed = False

    def fake(folder: Path, *args: str, **options: object) -> bytes:
        nonlocal failed
        if args[0] == "push":
            failed = True
            if push:
                real(folder, *args, **options)
            raise GitError("the connection was lost")
        return real(folder, *args, **options)

    def fake_refs(top: Path, *patterns: str) -> dict[str, str]:
        if failed and not ask:
            raise GitError("no network")
        return real_refs(top, *patterns)

    monkeypatch.setattr(score, "git", fake)
    monkeypatch.setattr(score, "remote_refs", fake_refs)


def numbers(record: ScoreRecord) -> ScoreRecord:
    """The record without what names the run: its time, and the report that lists other runs."""
    files = {name: digest for name, digest in record.files.items() if name != "report.md"}
    return replace(record, decided_at=NOW, files=files)


def test_a_failed_push_leaves_nothing_public_and_is_repeated_with_the_same_numbers(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = scoring.state()
    with monkeypatch.context() as patch, pytest.raises(ScoreError) as error:
        fail_push(patch, push=False, ask=True)
        scoring.score()
    assert "origin does not show the result" in str(error.value)
    assert "connection was lost" in str(error.value)
    after = scoring.state()
    assert {k: after[k] for k in after if k != "records"} == {
        k: before[k] for k in before if k != "records"
    }
    first = score.parse_score_record(scoring.store.run_file(1, 1, "report/score.json"), 1)
    second = scoring.score(clock=FakeClock(NOW + timedelta(days=3)))
    assert second.run == 2
    assert numbers(first) == numbers(second.record)
    assert scoring.public_record() == second.record


def test_a_push_that_worked_but_reported_a_failure_is_the_result(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    fail_push(monkeypatch, push=True, ask=True)
    scored = scoring.score()
    assert scoring.public_record() == scored.record
    assert git(scoring.repo, "rev-parse", BRANCH).strip() == scored.commit


@pytest.mark.parametrize("pushed", [True, False])
def test_a_push_with_an_unknown_result_is_settled_by_a_second_run(
    pushed: bool, scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match="cannot say whether"):
        fail_push(patch, push=pushed, ask=False)
        scoring.score()
    scored = scoring.score()
    assert scored.run == (1 if pushed else 2)
    assert len(scoring.runs()) == scored.run
    assert scoring.public_record() == scored.record


def test_a_remote_that_refuses_the_tag_gets_no_branch_either(scoring: ScorePlace) -> None:
    hook = scoring.origin / "hooks/update"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text('#!/bin/sh\ncase "$1" in refs/tags/*) exit 1;; esac\n')
    hook.chmod(0o755)
    before = scoring.remote()
    with pytest.raises(ScoreError, match="origin does not show the result"):
        scoring.score()
    assert scoring.remote() == before


def test_a_result_that_another_machine_pushed_first_stands(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = score.git

    def late(folder: Path, *args: str, **options: object) -> bytes:
        if args[0] == "push":
            git(scoring.origin, "update-ref", SCORE_TAG, MAIN)
        return real(folder, *args, **options)

    monkeypatch.setattr(score, "git", late)
    with pytest.raises(ScoreError, match="origin already has a result of cycle 1"):
        scoring.score()
    assert BRANCH not in scoring.remote()


@pytest.fixture
def crashed(scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch) -> ScorePlace:
    """The result is public, and the process was killed before it made the report's commit."""
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        patch.setattr(score, "_commit_report", stop)
        scoring.score()
    assert SCORE_TAG in scoring.remote()
    assert BRANCH not in scoring.state()["refs"]
    return scoring


def test_a_crash_after_the_push_is_finished_without_computing(
    crashed: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    refs, log = crashed.remote(), crashed.state()["records"]
    monkeypatch.setattr(score, "build_cycle_data", stop)
    # No time guard: the push fixed the result. The checkout can be anywhere.
    crashed.to_main()
    scored = crashed.score(clock=stop, submitter_check=None)
    assert (scored.run, scored.record) == (1, crashed.public_record())
    assert crashed.remote() == refs
    assert crashed.state()["records"] == log
    assert git(crashed.repo, "rev-parse", f"{BRANCH}^").strip() == refs[SCORE_TAG]
    assert "locked result" in crashed.report(BRANCH)


def test_a_finished_score_that_runs_again_gives_the_same_branch(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = scoring.score()
    before = scoring.state()
    monkeypatch.setattr(score, "build_cycle_data", stop)
    assert scoring.score().commit == first.commit
    assert scoring.state() == before


def test_a_failure_after_the_push_says_that_the_result_is_public(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*args: object) -> None:
        raise OSError("the disk is full")

    with monkeypatch.context() as patch:
        patch.setattr(score, "_commit_report", full)
        with pytest.raises(ScoreError, match="is public.*disk is full.*Run score again"):
            scoring.score()
    assert scoring.score().record == scoring.public_record()


def test_a_report_branch_with_other_content_is_never_replaced(crashed: ScorePlace) -> None:
    git(crashed.repo, "update-ref", BRANCH, "main")
    before = crashed.state()
    with pytest.raises(ScoreError, match="branch score/cycle-01.*something else"):
        crashed.score()
    assert crashed.state() == before


def test_a_report_that_changed_in_the_run_folder_is_not_published(crashed: ScorePlace) -> None:
    path = crashed.store.run_folder(1, 1) / "report/report.md"
    path.write_text(path.read_text() + "More.\n")
    before = crashed.state()
    with pytest.raises(ScoreError, match="report.md.*score.json names"):
        crashed.score()
    assert crashed.state() == before


def test_a_result_whose_report_is_merged_needs_no_finish(crashed: ScorePlace) -> None:
    crashed.merge({"cycles/01/report.md": "Read and merged.\n"}, pull=False)
    before = crashed.state()
    with pytest.raises(ScoreError, match="already has its result.*report is on main"):
        crashed.score()
    assert crashed.state() == before


def test_another_machine_cannot_score_the_cycle_again(scoring: ScorePlace) -> None:
    scoring.score()
    (scoring.records / "scores").rename(scoring.folder / "moved")
    before = scoring.state()
    with pytest.raises(ScoreError, match="already has its result.*--deviation"):
        scoring.score()
    assert scoring.state() == before


def test_a_result_of_another_machine_is_not_taken_for_an_unpublished_run_of_this_one(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch, pytest.raises(ScoreError, match="does not show"):
        fail_push(patch, push=False, ask=True)
        scoring.score()
    publish_score(scoring, replace(SHIPPED, cycle=1))
    before = scoring.state()
    with pytest.raises(ScoreError, match="already has its result.*--deviation"):
        scoring.score()
    assert scoring.state() == before


def test_a_branch_that_appears_at_the_last_moment_is_not_replaced(
    crashed: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = score.git

    def late(folder: Path, *args: str, **options: object) -> bytes:
        if args[0] == "update-ref":
            git(crashed.repo, "update-ref", BRANCH, "main")
        return real(folder, *args, **options)

    monkeypatch.setattr(score, "git", late)
    with pytest.raises(ScoreError, match="is public.*Run score again"):
        crashed.score()
    main = git(crashed.repo, "rev-parse", "main")
    assert git(crashed.repo, "rev-parse", BRANCH) == main
