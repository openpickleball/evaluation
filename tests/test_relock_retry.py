# SPDX-License-Identifier: AGPL-3.0-or-later
"""A relock that was interrupted, or whose push failed: a second run finishes or repeats it."""

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FakeClock
from open_evaluation import relock
from open_evaluation.lock_correction import CorrectionError, read_corrections
from open_evaluation.paths import GitError
from open_evaluation.records import Records
from open_evaluation.relock import RelockError
from open_evaluation.score_sources import read_locks
from relock_repo import (
    BRANCH_1,
    REASON,
    TAG_1,
    THURSDAY,
    correct,
    correct_wrongly,
    everything,
    release_template,
    wrong_template,
)
from score_repo import ScorePlace, copy_scoring

__all__ = ["release_template", "wrong_template"]  # fixtures

LATER = FakeClock(THURSDAY + timedelta(days=3))


class Stopped(BaseException):
    """Stands for a killed process: nothing in the package catches it."""


@pytest.fixture
def wrong(wrong_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    return copy_scoring(wrong_template, tmp_path)


def at_push(
    monkeypatch: pytest.MonkeyPatch, action: Callable[[Callable[[], None]], None], ask: bool = True
) -> None:
    """Call action in place of git push. It gets a function that does the push.

    With ask unset, the remote cannot be asked from then on.
    """
    real, real_refs = relock.git, relock.remote_refs
    pushed = False

    def fake(folder: Path, *args: str, **options: object) -> bytes:
        nonlocal pushed
        if args[0] != "push":
            return real(folder, *args, **options)
        pushed = True
        action(lambda: real(folder, *args, **options))
        return b""

    def fake_refs(top: Path, *patterns: str) -> dict[str, str]:
        if pushed and not ask:
            raise GitError("no network")
        return real_refs(top, *patterns)

    monkeypatch.setattr(relock, "git", fake)
    monkeypatch.setattr(relock, "remote_refs", fake_refs)


def fail(push: Callable[[], None]) -> None:
    raise GitError("the connection was lost")


def fail_after(push: Callable[[], None]) -> None:
    push()
    raise GitError("the connection was lost")


def stop_after(push: Callable[[], None]) -> None:
    push()
    raise Stopped


def stop(*args: object, **options: object) -> None:
    raise Stopped


def check_is_whole(place: ScorePlace) -> None:
    """The correction is public and recorded, and a score can read it."""
    assert place.store.pending_corrections(1) == []
    refs = place.remote()
    assert refs[TAG_1] == refs[BRANCH_1]
    assert git(place.repo, "rev-parse", TAG_1).strip() == refs[TAG_1]
    [correction] = read_corrections(place.store, 1)
    assert read_locks(place.repo, refs, place.store, 1).lock == correction.lock


def test_a_failed_push_keeps_its_record_and_is_repeated(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = everything(wrong)
    with monkeypatch.context() as patch, pytest.raises(RelockError) as error:
        at_push(patch, fail)
        correct(wrong)
    assert "origin does not show the correction" in str(error.value)
    assert "connection was lost" in str(error.value)
    assert "Run relock again" in str(error.value)
    [(number, left)] = wrong.store.pending_corrections(1)
    assert number == 1
    after = everything(wrong)
    # Only the private record is left, in case the remote completes the push later.
    assert {k: after[k] for k in after if k != "all records"} == {
        k: before[k] for k in before if k != "all records"
    }
    assert wrong.store.corrections(1) == {}
    done = correct(wrong, clock=LATER, reason="A better reason.")
    assert (done.commit != left, done.finished) == (True, False)
    assert done.correction.reason == "A better reason."
    check_is_whole(wrong)


def test_a_failed_push_that_the_remote_completes_later_is_finished(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    for _ in range(2):
        with monkeypatch.context() as patch, pytest.raises(RelockError):
            at_push(patch, fail)
            correct(wrong, clock=FakeClock(THURSDAY), reason=f"Try {_}.")
    pending = wrong.store.pending_corrections(1)
    assert len(pending) == 2
    _, landed = pending[0]
    git(wrong.repo, "push", "-q", "origin", f"{landed}:{BRANCH_1}", f"{landed}:{TAG_1}")
    done = correct(wrong)
    assert (done.commit, done.finished) == (landed, True)
    # The other try can never become public now.
    check_is_whole(wrong)


def test_a_push_that_worked_but_reported_a_failure_is_a_correction(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    at_push(monkeypatch, fail_after)
    assert correct(wrong).commit == wrong.remote()[TAG_1]
    check_is_whole(wrong)


@pytest.mark.parametrize("action", [fail, fail_after])
def test_a_push_with_an_unknown_result_is_settled_by_a_second_run(
    action: Callable[[Callable[[], None]], None],
    wrong: ScorePlace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with monkeypatch.context() as patch, pytest.raises(RelockError, match="cannot say whether"):
        at_push(patch, action, ask=False)
        correct(wrong)
    [(_, left)] = wrong.store.pending_corrections(1)
    done = correct(wrong, clock=LATER)
    assert (done.commit == left, done.finished) == ((action is fail_after,) * 2)
    check_is_whole(wrong)


def test_a_crash_after_the_push_is_finished_anywhere_and_without_a_wheel(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        at_push(patch, stop_after)
        correct(wrong)
    refs = wrong.remote()
    assert wrong.store.corrections(1) == {}
    # Neither the checkout nor the options matter now.
    wrong.to_main()
    (wrong.repo / "new.txt").write_text("x")
    done = correct(
        wrong, release_wheel=wrong.folder / "gone.whl", clock=stop, reason="Another reason."
    )
    assert (done.commit, done.finished) == (refs[TAG_1], True)
    assert done.correction.reason == REASON
    assert done.changed == ("method_sha256", "locked_release.installed_files_sha256")
    assert wrong.remote() == refs
    check_is_whole(wrong)


def test_a_crash_after_the_push_is_finished_without_the_objects(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The checkout can be another clone than the one that pushed."""
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        at_push(patch, stop_after)
        correct(wrong)
    git(wrong.repo, "update-ref", "-d", BRANCH_1.replace("heads", "remotes/origin"))
    git(wrong.repo, "gc", "-q", "--prune=now")
    correct(wrong)
    check_is_whole(wrong)


def test_a_crash_between_the_final_record_and_the_drop_is_finished(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = Path.unlink

    def stop_at_pending(path: Path, missing_ok: bool = False) -> None:
        if ".pending-" in path.name:
            raise Stopped
        real(path, missing_ok)

    with monkeypatch.context() as patch, pytest.raises(Stopped):
        patch.setattr(Path, "unlink", stop_at_pending)
        correct(wrong)
    assert len(wrong.store.corrections(1)) == len(wrong.store.pending_corrections(1)) == 1
    assert correct(wrong).finished
    check_is_whole(wrong)


def test_a_relock_that_another_one_finished_is_a_correction(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    others = []

    def finish_elsewhere(push: Callable[[], None]) -> None:
        push()
        others.append(correct(wrong))

    with monkeypatch.context() as patch:
        at_push(patch, finish_elsewhere)
        done = correct(wrong)
    [other] = others
    assert (done.finished, other.finished) == (False, True)
    assert (done.commit, done.correction) == (other.commit, other.correction)
    check_is_whole(wrong)


def test_two_runs_that_finish_the_same_correction_both_say_so(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other one is done after this one has seen the unfinished record."""
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        at_push(patch, stop_after)
        correct(wrong)
    real = Records.pending_corrections
    others = []

    def late(store: Records, cycle: int) -> list[tuple[int, str]]:
        found = real(store, cycle)
        with monkeypatch.context() as patch:
            patch.setattr(Records, "pending_corrections", real)
            others.append(correct(wrong))
        return found

    with monkeypatch.context() as patch:
        patch.setattr(Records, "pending_corrections", late)
        done = correct(wrong)
    assert done == others[0]
    assert done.finished
    check_is_whole(wrong)


def test_a_second_correction_that_was_interrupted_is_finished(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = correct_wrongly(wrong, **{"METHOD.md": "0" * 64})
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        patch.setattr(Records, "finish_correction", stop)
        correct(wrong)
    done = correct(wrong)
    assert (done.correction.number, done.correction.corrects) == (2, first.commit)
    assert done.changed == ("method_sha256",)
    assert len(read_corrections(wrong.store, 1)) == 2


def test_a_record_that_cannot_be_written_says_that_the_correction_is_public(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*args: object) -> None:
        raise OSError("the disk is full")

    with monkeypatch.context() as patch:
        patch.setattr(Records, "finish_correction", full)
        with pytest.raises(RelockError, match="public on origin.*disk is full.*Run relock again"):
            correct(wrong)
    assert correct(wrong).finished
    check_is_whole(wrong)


def test_nothing_is_pushed_when_the_record_cannot_be_kept(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*args: object) -> None:
        raise OSError("the disk is full")

    before = everything(wrong)
    monkeypatch.setattr(Records, "write_pending_correction", full)
    with pytest.raises(OSError, match="disk is full"):
        correct(wrong)
    assert everything(wrong) == before


def test_a_push_that_loses_to_another_correction_says_so(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = wrong.remote()["refs/heads/main"]

    def lose(push: Callable[[], None]) -> None:
        git(wrong.origin, "update-ref", TAG_1, other)
        push()

    at_push(monkeypatch, lose)
    with pytest.raises(RelockError, match=f"already has.*{other}"):
        correct(wrong)
    assert BRANCH_1 not in wrong.remote()
    assert wrong.store.corrections(1) == {}


@pytest.fixture
def crashed(wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch) -> ScorePlace:
    """The correction is public, and the process was killed before anything else."""
    with monkeypatch.context() as patch, pytest.raises(Stopped):
        at_push(patch, stop_after)
        correct(wrong)
    return wrong


def test_a_local_tag_of_another_commit_is_refused_before_the_record_is_final(
    crashed: ScorePlace,
) -> None:
    git(crashed.repo, "update-ref", TAG_1, "HEAD")
    before = everything(crashed)
    with pytest.raises(RelockError, match="tag cycle-01-lock-r1.*Delete the local one"):
        correct(crashed)
    assert everything(crashed) == before
    git(crashed.repo, "update-ref", "-d", TAG_1)
    correct(crashed)
    check_is_whole(crashed)


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ("The digest", "A digest", RelockError),
        ('"number": 1', '"number": 2', CorrectionError),
    ],
)
def test_an_unfinished_record_that_is_not_the_public_one_is_refused(
    old: str, new: str, error: type[Exception], crashed: ScorePlace
) -> None:
    [path] = (crashed.records / "corrections/cycle-01").iterdir()
    text = path.read_text()
    assert text.count(old) == 1
    path.write_text(text.replace(old, new))
    before = everything(crashed)
    with pytest.raises(error):
        correct(crashed)
    assert everything(crashed) == before
