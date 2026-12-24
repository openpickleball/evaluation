# SPDX-License-Identifier: AGPL-3.0-or-later
"""A correction whose relock stopped halfway never blocks a count or a score.

Before the push landed, it is as if it were not there. After that, origin has the
correction, and the unfinished private record is used as a finished one would be.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FakeClock, Place, at
from open_evaluation import relock
from open_evaluation.count import CountError, run_count
from open_evaluation.lock_correction import lock_in_force, read_corrections, read_lock
from open_evaluation.paths import GitError
from open_evaluation.records import Records
from open_evaluation.relock import RelockError
from open_evaluation.score_sources import CycleLocks, ScoreError, read_locks
from open_evaluation.typed_json import decode, encode
from open_evaluation.window import Stop
from relock_repo import (
    DIGEST,
    THURSDAY,
    WRONG,
    add_third_lock,
    build_wrong,
    correct,
    correct_wrongly,
    release_template,
    same_numbers,
    wrong_template,
)
from score_repo import BRANCH, LATER, ScorePlace, copy_scoring
from test_relock_retry import Stopped, at_push, stop, stop_after

__all__ = ["release_template", "wrong_template"]  # fixtures


def interrupt(place: ScorePlace, cycle: int, *, landed: bool) -> str:
    """Relock a cycle at its tag, and kill it just before or just after the push.

    It gives the commit that the unfinished record is kept under.
    """
    place.to_tag(cycle)
    with pytest.MonkeyPatch.context() as patch, pytest.raises(Stopped):
        at_push(patch, stop_after if landed else stop)
        correct(place, cycle)
    assert place.store.corrections(cycle) == {}
    [(number, commit)] = place.store.pending_corrections(cycle)
    assert number == 1
    assert (f"refs/tags/cycle-{cycle:02d}-lock-r1" in place.remote()) == landed
    return commit


def read(place: ScorePlace, cycle: int) -> CycleLocks:
    return read_locks(place.repo, place.remote(), place.store, cycle)


def count_second(place: ScorePlace) -> tuple[int, Stop | None]:
    """Count the window of the second cycle on a Monday."""
    run = run_count(place.data, place.records, lambda: at(date(2027, 3, 22)))
    return run.cycle, run.stop


def pending_path(place: ScorePlace, cycle: int) -> Path:
    [path] = (place.records / f"corrections/cycle-{cycle:02d}").iterdir()
    return path


@pytest.fixture
def wrong(wrong_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    """The first cycle's record has a wrong engine digest and a wrong hash of METHOD.md."""
    return copy_scoring(wrong_template, tmp_path)


@pytest.fixture(scope="session")
def next_wrong_template(
    release_template: Place, tmp_path_factory: pytest.TempPathFactory
) -> ScorePlace:
    """The second lock was recorded wrong, and the first cycle can be scored."""
    return build_wrong(release_template, tmp_path_factory.mktemp("next"), {2: DIGEST})


@pytest.fixture
def next_wrong(next_wrong_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    return copy_scoring(next_wrong_template, tmp_path)


# Not on origin.


def fail_push(place: ScorePlace, cycle: int) -> None:
    def fail(*args: object, **options: object) -> bytes:
        if args[1] == "push":
            raise GitError("the connection was lost")
        return real(*args, **options)

    real = relock.git
    place.to_tag(cycle)
    with pytest.MonkeyPatch.context() as patch, pytest.raises(RelockError, match="push failed"):
        patch.setattr(relock, "git", fail)
        correct(place, cycle)
    assert len(place.store.pending_corrections(cycle)) == 1


def stop_before(place: ScorePlace, cycle: int) -> None:
    interrupt(place, cycle, landed=False)


NOT_PUBLIC: list[Callable[[ScorePlace, int], None]] = [stop_before, fail_push]


@pytest.mark.parametrize("leave", NOT_PUBLIC)
def test_a_count_goes_on_without_a_correction_that_is_not_public(
    leave: Callable[[ScorePlace, int], None], next_wrong: ScorePlace
) -> None:
    leave(next_wrong, 2)
    assert lock_in_force(next_wrong.store, 2) == read_lock(next_wrong.store, 2)
    assert count_second(next_wrong) == (2, None)


@pytest.mark.parametrize("leave", NOT_PUBLIC)
def test_the_score_before_goes_on_without_a_correction_that_is_not_public(
    leave: Callable[[ScorePlace, int], None], next_wrong: ScorePlace
) -> None:
    leave(next_wrong, 2)
    next_wrong.to_tag(1)
    assert read(next_wrong, 1).following == read_lock(next_wrong.store, 2)
    assert next_wrong.score().record is not None


def test_the_score_of_the_cycle_goes_on_without_a_correction_that_is_not_public(
    wrong: ScorePlace,
) -> None:
    """The last correction is right. Another one of it was begun and never pushed."""
    done = correct(wrong)
    other = replace(done.correction, number=2, corrects=done.commit, lock=read_lock(wrong.store, 1))
    wrong.store.write_pending_correction(1, 2, "f" * 40, encode(other))
    assert lock_in_force(wrong.store, 1) == done.correction.lock
    assert wrong.score().record is not None


def test_the_score_after_goes_on_without_a_correction_that_is_not_public(
    wrong: ScorePlace,
) -> None:
    interrupt(wrong, 1, landed=False)
    add_third_lock(wrong)
    locks = read(wrong, 2)
    assert locks.previous == read_lock(wrong.store, 1)
    assert (locks.corrections, locks.unread_corrections) == ((), ())


def test_a_wrong_lock_is_still_refused_while_its_correction_is_not_public(
    wrong: ScorePlace,
) -> None:
    interrupt(wrong, 1, landed=False)
    with pytest.raises(ScoreError, match="METHOD.md: the sha256.*open-eval relock"):
        wrong.score()


# On origin, and the final record is missing.


def test_a_public_correction_with_an_unfinished_record_scores_its_cycle(
    wrong: ScorePlace, wrong_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> None:
    interrupt(wrong, 1, landed=True)
    correction = decode(relock.LockCorrection, pending_path(wrong, 1).read_bytes())
    locks = read(wrong, 1)
    assert locks.lock == correction.lock
    assert [step.correction for step in locks.corrections] == [correction]
    finished = copy_scoring(wrong_template, tmp_path_factory.mktemp("finished"))
    correct(finished)
    assert same_numbers(wrong.score().record, finished.score().record)
    # A score only reads it. The next relock makes it final.
    assert wrong.store.corrections(1) == {}
    assert correct(wrong).finished
    assert read_corrections(wrong.store, 1) == (correction,)


def test_a_public_correction_with_an_unfinished_record_scores_the_cycle_before(
    next_wrong: ScorePlace,
) -> None:
    interrupt(next_wrong, 2, landed=True)
    correction = decode(relock.LockCorrection, pending_path(next_wrong, 2).read_bytes())
    next_wrong.to_tag(1)
    assert read(next_wrong, 1).following == correction.lock
    assert next_wrong.score().record is not None


def test_a_public_correction_with_an_unfinished_record_scores_the_cycle_after(
    release_template: Place, tmp_path: Path, no_flush: None
) -> None:
    place = build_wrong(release_template, tmp_path, {1: WRONG["commit"]})
    interrupt(place, 1, landed=True)
    correction = decode(relock.LockCorrection, pending_path(place, 1).read_bytes())
    place.score()
    git(place.repo, "push", "-q", "origin", BRANCH)
    add_third_lock(place)
    locks = read(place, 2)
    assert (locks.previous, locks.previous_corrected) == (correction.lock, ())
    assert [step.correction for step in locks.corrections] == [correction]
    commit = place.score(2, clock=FakeClock(LATER)).commit
    text = place.report(commit, folder="cycles/02")
    changes = text.split("## Changes since the previous cycle")[1].split("\n## ")[0]
    assert "original record" not in changes


def test_an_unfinished_second_correction_stands_on_the_finished_first(wrong: ScorePlace) -> None:
    correct_wrongly(wrong, **{"METHOD.md": "0" * 64})
    done = correct(wrong)
    folder = wrong.records / "corrections/cycle-01"
    (folder / "r2.json").rename(folder / f"r2.pending-{done.commit}.json")
    assert read(wrong, 1).lock == done.correction.lock


def test_a_record_that_becomes_final_meanwhile_is_read(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another process finishes the correction after the score has listed the final ones."""
    commit = interrupt(wrong, 1, landed=True)
    real = Records.corrections

    def late(store: Records, cycle: int) -> dict[int, bytes]:
        found = real(store, cycle)
        if store.pending_corrections(cycle):
            store.finish_correction(cycle, 1, commit)
        return found

    monkeypatch.setattr(Records, "corrections", late)
    assert len(read(wrong, 1).corrections) == 1


def test_a_record_that_becomes_final_between_two_looks_is_read(
    wrong: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is not final at the first look, and not unfinished any more at the second."""
    commit = interrupt(wrong, 1, landed=True)
    data = pending_path(wrong, 1).read_bytes()
    real = Path.read_bytes

    def late(path: Path) -> bytes:
        if path.name == "r1.json" and not path.exists():
            wrong.store.finish_correction(1, 1, commit)
            raise FileNotFoundError(path)
        return real(path)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", late)
        found = wrong.store.correction_at(1, 1, commit)
    assert found == data


def check_refused(place: ScorePlace, why: str) -> None:
    before = place.state()
    with pytest.raises(ScoreError, match=f"cycle-01-lock-r1, which this version cannot.*{why}"):
        place.score()
    assert place.state() == before


def test_an_unfinished_record_under_another_commit_is_not_used(wrong: ScorePlace) -> None:
    interrupt(wrong, 1, landed=True)
    path = pending_path(wrong, 1)
    # Its bytes are right, and only its name is not.
    path.rename(path.with_name(f"r1.pending-{'f' * 40}.json"))
    check_refused(wrong, "has no record of it")


def test_an_unfinished_record_of_another_try_does_not_hide_the_right_one(
    wrong: ScorePlace,
) -> None:
    interrupt(wrong, 1, landed=False)
    old = pending_path(wrong, 1)
    old.rename(old.with_name(f"r1.pending-{'0' * 40}.json"))
    done = correct(wrong, clock=FakeClock(THURSDAY), reason="Another try.")
    folder = wrong.records / "corrections/cycle-01"
    (folder / "r1.json").rename(folder / f"r1.pending-{done.commit}.json")
    (folder / f"r1.pending-{'0' * 40}.json").write_bytes(b"{")
    assert read(wrong, 1).lock == done.correction.lock


@pytest.mark.parametrize(
    ("old", "new", "why"),
    [
        ("The digest", "A digest", "does not give cycles/01/lock-r1.md again"),
        ('"number": 1', '"number": 2', "its number is 2"),
        ('"rows_after_lock_date": 0', '"rows_after_lock_date": 9', "changes rows_after_lock_date"),
    ],
)
def test_an_unfinished_record_gets_every_check_of_a_final_one(
    old: str, new: str, why: str, wrong: ScorePlace
) -> None:
    interrupt(wrong, 1, landed=True)
    path = pending_path(wrong, 1)
    text = path.read_text()
    assert text.count(old) == 1
    path.write_text(text.replace(old, new))
    check_refused(wrong, why)


def test_a_public_correction_with_an_unfinished_record_stops_no_count(
    next_wrong: ScorePlace,
) -> None:
    """The lock names a wrong digest, which no count compares."""
    interrupt(next_wrong, 2, landed=True)
    assert count_second(next_wrong) == (2, None)


@pytest.mark.parametrize(
    "name", ["locked_release.parameter_fingerprint", "locked_release.parameter_set"]
)
@pytest.mark.parametrize("landed", [True, False])
def test_a_count_that_the_lock_itself_stops_names_the_unfinished_correction(
    landed: bool, name: str, release_template: Place, tmp_path: Path, no_flush: None
) -> None:
    """A count reads no origin, so the original record stands until relock finishes."""
    place = build_wrong(release_template, tmp_path, {2: WRONG[name]})
    with pytest.raises(CountError, match="cycle 2 locked") as alone:
        count_second(place)
    assert "unfinished" not in str(alone.value)
    interrupt(place, 2, landed=landed)
    with pytest.raises(CountError) as error:
        count_second(place)
    assert str(error.value) == (
        f"{alone.value} A correction of the lock of cycle 2 is unfinished on this machine. Run "
        "open-eval relock again to finish it."
    )
    correct(place, 2)
    assert count_second(place) == (2, None)
