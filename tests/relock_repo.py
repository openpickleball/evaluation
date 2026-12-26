# SPDX-License-Identifier: AGPL-3.0-or-later
"""Throwaway repositories whose locks were recorded wrong on purpose, and their correction.

The remote is a local folder, as in lock_repo.py, so no test can relock for real. The
release has a wheel of its own here, made from the files of the installed engine.
"""

import hashlib
import json
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from conftest import git
from lock_repo import FakeClock, Place, at, copy_place
from open_evaluation import lock, relock
from open_evaluation.lock_record import EngineLock, LockRecord, render_lock
from open_evaluation.release import read_release
from open_evaluation.relock import Relocked, run_relock
from open_evaluation.score_record import ScoreRecord
from open_evaluation.score_sources import Base
from open_evaluation.typed_json import encode
from open_evaluation.window import Stop
from score_repo import AFTER as SECOND_WINDOW
from score_repo import HISTORY, LATE, WINDOW, ScorePlace, add_third_lock, build_scoring
from test_candidate import make_wheel
from test_older_windows import FOURTH_LOCK, THIRD_STOP, THIRD_WINDOW
from test_score_retry import numbers

type Change = Callable[[LockRecord], LockRecord]

REASON = "The digest was of another folder."
# A Thursday afternoon, outside every session.
THURSDAY = datetime(2027, 3, 18, 17, 5, 9, 250000, tzinfo=UTC)
FILE_1, FILE_2 = "cycles/01/lock-r1.md", "cycles/01/lock-r2.md"
TAG_1, TAG_2 = "refs/tags/cycle-01-lock-r1", "refs/tags/cycle-01-lock-r2"
BRANCH_1, BRANCH_2 = "refs/heads/lock/cycle-01-r1", "refs/heads/lock/cycle-01-r2"


def fields_wrong(**values: object) -> Change:
    return lambda record: replace(record, **values)


def release_wrong(**values: object) -> Change:
    return lambda record: replace(record, locked_release=replace(record.locked_release, **values))


# A candidate that no plan of these repositories has.
INVENTED = EngineLock("engine", "9.9.9", "e" * 64, None, "e" * 64, "v1", "e" * 16)
WRONG: dict[str, Change] = {
    "commit": fields_wrong(commit="e" * 40),
    "rule": fields_wrong(rule="feature"),
    "standard_plan_reason": fields_wrong(standard_plan_reason="stale_plan"),
    "method_sha256": fields_wrong(method_sha256="e" * 64),
    "plan_sha256": fields_wrong(plan_sha256="e" * 64),
    "cycle_json_sha256": fields_wrong(cycle_json_sha256="e" * 64),
    "release_json_sha256": fields_wrong(release_json_sha256="e" * 64),
    "package_sha256": fields_wrong(package_sha256="e" * 64),
    "locked_release.kind": release_wrong(kind="engine"),
    "locked_release.version": release_wrong(version="0.9.0"),
    "locked_release.wheel_sha256": release_wrong(wheel_sha256="e" * 64),
    "locked_release.installed_files_sha256": release_wrong(installed_files_sha256="e" * 64),
    "locked_release.package_sha256": release_wrong(package_sha256="e" * 64),
    "locked_release.parameter_set": release_wrong(parameter_set="v9"),
    "locked_release.parameter_fingerprint": release_wrong(parameter_fingerprint="e" * 16),
    "candidate": fields_wrong(candidate=INVENTED),
}
DIGEST = WRONG["locked_release.installed_files_sha256"]


@contextmanager
def wrong_locks(changes: Mapping[int, Change]) -> Iterator[None]:
    """While this is open, the lock of each of these cycles writes a record with its change."""

    def changed(record: LockRecord) -> LockRecord:
        return changes.get(record.cycle, lambda one: one)(record)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(lock, "render_lock", lambda record: render_lock(changed(record)))
        patch.setattr(lock, "encode", lambda record: encode(changed(record)))
        yield


def build_release(template: Place, folder: Path) -> Place:
    """The repository of a lock test, whose release.json and uv.lock name a wheel beside it."""
    place = copy_place(template, folder)
    version = read_release(place.repo / "release.json").engine_version
    wheel = make_wheel(release_wheel(place), version=version)
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    old = json.loads((place.repo / "release.json").read_text())["wheel_sha256"]
    for name in ("release.json", "uv.lock"):
        text = (place.repo / name).read_text()
        assert text.count(old) == 1
        (place.repo / name).write_text(text.replace(old, digest))
    git(place.repo, "commit", "-qam", "Use the wheel of the tests")
    git(place.repo, "push", "-q", "origin", "main")
    return place


def release_wheel(place: Place) -> Path:
    return place.folder / "release.whl"


def build_wrong(
    release: Place, folder: Path, changes: Mapping[int, Change], **options: object
) -> ScorePlace:
    """Two locked cycles, of which these were recorded wrong. It stands at the first tag."""
    with wrong_locks(changes):
        return build_scoring(release, folder, **options)


def add_fourth_lock(place: ScorePlace) -> None:
    """End the third cycle after add_third_lock, and lock the fourth."""
    place.to_main()
    place.write_data(*HISTORY, LATE, *WINDOW, *SECOND_WINDOW, *THIRD_WINDOW)
    place.write_run(FOURTH_LOCK, Stop(THIRD_STOP, True, FOURTH_LOCK, "c" * 12), cycle=3)
    place.lock(4, FakeClock(at(FOURTH_LOCK)))


def correct(place: Place, cycle: int = 1, **options: object) -> Relocked:
    """Relock on a Thursday afternoon. The checkout has to be at the tag of the cycle's lock."""
    place.assert_local()
    chosen = {
        "reason": REASON,
        "release_wheel": release_wheel(place),
        "clock": FakeClock(THURSDAY),
    } | options
    return run_relock(place.repo, place.records, cycle, **chosen)


def correct_wrongly(place: Place, cycle: int = 1, **values: str) -> Relocked:
    """A correction that is wrong itself, because relock is told these hashes of the files."""
    real = relock.read_base

    def wrong(*args: object) -> Base:
        base = real(*args)
        return replace(base, files=base.files | values)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(relock, "read_base", wrong)
        return correct(place, cycle)


def everything(place: ScorePlace) -> dict[str, object]:
    """All that a refused relock must leave as it was, every private record included."""
    files = {path: path.read_bytes() for path in place.records.rglob("*") if path.is_file()}
    return place.state() | {"all records": files}


def same_numbers(one: ScoreRecord, other: ScoreRecord) -> bool:
    """Whether two results are the same but for the run, the words, and the lock's commit."""
    first, second = numbers(one), numbers(other)
    return first == replace(second, lock_commit=first.lock_commit)


@pytest.fixture(scope="session")
def release_template(lock_template: Place, tmp_path_factory: pytest.TempPathFactory) -> Place:
    """The repository of the lock tests, with the wheel of its release beside it."""
    return build_release(lock_template, tmp_path_factory.mktemp("release"))


@pytest.fixture(scope="session")
def wrong_template(release_template: Place, tmp_path_factory: pytest.TempPathFactory) -> ScorePlace:
    """Two locked cycles. The first one's record has a wrong digest and a wrong hash."""

    def change(record: LockRecord) -> LockRecord:
        return WRONG["method_sha256"](DIGEST(record))

    return build_wrong(release_template, tmp_path_factory.mktemp("wrong"), {1: change})


__all__ = ["add_third_lock"]
