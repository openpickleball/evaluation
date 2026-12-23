# SPDX-License-Identifier: AGPL-3.0-or-later
"""No run deletes a private record of a lock that is public, or can still become so."""

from datetime import timedelta
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FIRST_LOCK, FakeClock, Place, at
from open_evaluation import count, lock
from open_evaluation.cli import main
from open_evaluation.lock import LockError
from open_evaluation.lock_record import LockRecord
from open_evaluation.paths import GitError
from open_evaluation.records import Records, RecordsError
from open_evaluation.typed_json import decode
from open_evaluation.window import Stop

BRANCH, TAG = "refs/heads/lock/cycle-01", "refs/tags/cycle-01-lock"
COMMIT = "a" * 40


class Stopped(BaseException):
    """Stands for a killed process: nothing in the package catches it."""


def commit_at(repository: Path, ref: str) -> str:
    return git(repository, "for-each-ref", "--format=%(objectname)", ref).strip()


def at_push(monkeypatch: pytest.MonkeyPatch, action: object) -> None:
    """Call action in place of git push. It gets a function that does the push."""
    real = lock.git

    def fake(folder: Path, *args: str, **options: object) -> bytes:
        if args[0] != "push":
            return real(folder, *args, **options)
        action(lambda: real(folder, *args, **options))
        return b""

    monkeypatch.setattr(lock, "git", fake)


def fail(push: object) -> None:
    raise GitError("the connection was lost")


def stop_after(push: object) -> None:
    push()
    raise Stopped


def failed_lock(place: Place, monkeypatch: pytest.MonkeyPatch) -> tuple[str, str]:
    """Lock with a push that fails. Returns the message, and the commit of the record left."""
    with monkeypatch.context() as patch:
        at_push(patch, fail)
        with pytest.raises(LockError) as error:
            place.lock()
    [left] = place.store.pending(1)
    return str(error.value), left


def test_a_failed_push_keeps_its_record_and_says_what_is_known(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    message, _ = failed_lock(place, monkeypatch)
    assert "origin does not show the lock" in message
    assert "un lock again" in message
    assert "nothing was locked" not in message


def test_a_push_that_the_remote_completes_later_is_finished(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, left = failed_lock(place, monkeypatch)
    git(place.repo, "push", "-q", "origin", f"{left}:{BRANCH}", f"{left}:{TAG}")
    locked = place.lock(clock=FakeClock(at(FIRST_LOCK + timedelta(days=2), 15)))
    assert locked.commit == left
    assert decode(LockRecord, place.store.lock(1)) == locked.record
    assert place.store.pending(1) == []


def test_a_record_that_never_became_public_stays_until_the_cycle_is_locked(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, left = failed_lock(place, monkeypatch)
    (place.repo / "new.txt").write_text("x")
    with pytest.raises(LockError, match="uncommitted"):
        place.lock()
    assert place.store.pending(1) == [left]
    (place.repo / "new.txt").unlink()
    place.lock(clock=FakeClock(at(FIRST_LOCK + timedelta(weeks=1))))
    assert place.store.pending(1) == []


def test_a_push_that_loses_to_another_lock_says_so(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = commit_at(place.origin, "refs/heads/main")

    def lose(push: object) -> None:
        git(place.origin, "update-ref", TAG, other)
        fail(push)

    at_push(monkeypatch, lose)
    with pytest.raises(LockError, match=other) as error:
        place.lock()
    assert "nothing was locked" not in str(error.value)


def test_a_lock_that_another_run_finished_is_a_lock(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    others = []

    def finish_elsewhere(push: object) -> None:
        push()
        others.append(place.lock())

    with monkeypatch.context() as patch:
        at_push(patch, finish_elsewhere)
        locked = place.lock()
    assert others == [locked]
    assert commit_at(place.origin, TAG) == locked.commit
    assert place.store.locked_cycles() == [1]
    assert place.store.pending(1) == []


def test_a_local_tag_of_another_commit_is_refused_before_the_record_is_final(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch:
        at_push(patch, stop_after)
        with pytest.raises(Stopped):
            place.lock()
    git(place.repo, "update-ref", TAG, "HEAD")
    with pytest.raises(LockError, match="tag cycle-01-lock"):
        place.lock()
    assert place.store.locked_cycles() == []
    assert len(place.store.pending(1)) == 1
    git(place.repo, "update-ref", "-d", TAG)
    assert place.lock().commit == commit_at(place.origin, TAG)


@pytest.fixture
def records(tmp_path: Path) -> Records:
    return Records(tmp_path / "private")


def test_the_same_record_can_be_written_twice(records: Records) -> None:
    records.write_pending(1, COMMIT, b"lock", b"history")
    folder = records.root / "locks" / f"cycle-01.pending-{COMMIT}"
    before = {path.name: path.stat().st_ino for path in folder.iterdir()}
    records.write_pending(1, COMMIT, b"lock", b"history")
    assert {path.name: path.stat().st_ino for path in folder.iterdir()} == before


@pytest.mark.parametrize(("lock_text", "history"), [(b"x", b"history"), (b"lock", b"x")])
def test_another_record_of_the_same_commit_is_refused(
    lock_text: bytes, history: bytes, records: Records
) -> None:
    records.write_pending(1, COMMIT, b"lock", b"history")
    with pytest.raises(RecordsError):
        records.write_pending(1, COMMIT, lock_text, history)
    assert records.pending_lock(1, COMMIT) == b"lock"


def test_a_record_that_was_half_written_is_completed(records: Records) -> None:
    records.write_pending(1, COMMIT, b"lock", b"history")
    folder = records.root / "locks" / f"cycle-01.pending-{COMMIT}"
    (folder / "lock.json").unlink()
    records.write_pending(1, COMMIT, b"lock", b"history")
    assert records.pending_lock(1, COMMIT) == b"lock"


def test_another_record_of_the_same_commit_stops_the_push(
    place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = Records.write_pending

    def planted(self: Records, cycle: int, commit: str, record: bytes, history: bytes) -> None:
        real(self, cycle, commit, b"{}", history)
        real(self, cycle, commit, record, history)

    monkeypatch.setattr(Records, "write_pending", planted)
    with pytest.raises(RecordsError):
        place.lock()
    assert commit_at(place.origin, TAG) == ""


def test_the_count_says_that_a_lock_may_be_unfinished_beside_its_usual_line(
    place: Place, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    place.lock()
    monday = FIRST_LOCK + timedelta(weeks=2)
    place.write_run(
        monday - timedelta(weeks=1),
        Stop(FIRST_LOCK + timedelta(days=4), True, monday - timedelta(weeks=1), "a" * 12),
    )
    place.store.write_pending(2, COMMIT, b"{}", b"history")
    real = count.run_count
    clock = FakeClock(at(monday))
    monkeypatch.setattr(count, "run_count", lambda *args: real(*args, clock))
    assert main(["count", "--data", str(place.data), "--records", str(place.records)]) == 0
    out = capsys.readouterr().out
    assert "lock of cycle 2 was started and may be unfinished" in out
    assert "Cycle 2 is late. Its lock needs --late-reason." in out
