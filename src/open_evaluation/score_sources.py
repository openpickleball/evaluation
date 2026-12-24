# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a score starts from: the public locks, the commit that runs, and what differs.

A lock is what its tag on origin holds. The private record beside it has more
fields, so it is used only once it gives the public file again, byte for byte.
"""

import hashlib
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, fields, replace
from datetime import date, datetime
from itertools import pairwise
from pathlib import Path

from . import OpenEvalError
from .candidate import candidate_lock, check_candidate_rule, release_lock
from .commits import fetch
from .count import read_runs
from .cycle_plan import (
    Candidate,
    CyclePlan,
    CyclePlanError,
    EngineCandidate,
    InRepositoryCandidate,
    cycle_label,
    parse_cycle_plan,
)
from .export_day import export_time
from .lock_record import EngineLock, LockRecord, render_lock
from .paths import git
from .records import Records, RecordsError
from .release import EngineRecord, check_engine_against, parse_release
from .source import PACKAGE_FOLDER, Package, files_at, package_at, running_package
from .terms import HASH_LIST, MissingHashListError, parse_hashes
from .typed_json import JsonError, decode
from .window import Stop

MAIN = "refs/heads/main"
METHOD_FILE = "METHOD.md"
_RELEASE_FILE = "release.json"
_UV_LOCK = "uv.lock"
_HASHES = HASH_LIST.as_posix()


class ScoreError(OpenEvalError):
    """The cycle cannot be scored, or not in this way."""


@dataclass(frozen=True)
class CycleNames:
    """What a cycle's folder, tags and branches are called."""

    cycle: int

    @property
    def label(self) -> str:
        return cycle_label(self.cycle)

    @property
    def folder(self) -> str:
        return f"cycles/{self.label}"

    @property
    def lock_tag(self) -> str:
        return f"refs/tags/cycle-{self.label}-lock"

    @property
    def score_tag(self) -> str:
        return f"refs/tags/cycle-{self.label}-score"

    @property
    def branch(self) -> str:
        return f"refs/heads/score/cycle-{self.label}"

    def deviation_branch(self, number: int | str) -> str:
        return f"{self.branch}-deviation-{number}"


@dataclass(frozen=True)
class OlderWindow:
    """The window of an earlier cycle, both days included."""

    cycle: int
    start: date
    stop: date


@dataclass(frozen=True)
class CycleLocks:
    """The locks around a cycle. commit is the one that its own lock tag names.

    missed_mondays are those of the cycle's weekly counts, up to the last one. previous is
    the original lock of the cycle before, and previous_corrected the tags that correct it.
    older_windows are the windows of the cycles before the previous one, oldest first, and
    windows_left_out those of these cycles whose days no usable lock record gives.
    """

    commit: str
    lock: LockRecord
    following: LockRecord
    previous: LockRecord | None
    stopped: Stop
    missed_mondays: tuple[date, ...]
    older_windows: tuple[OlderWindow, ...]
    previous_corrected: tuple[str, ...] = ()
    windows_left_out: tuple[int, ...] = ()

    @property
    def export_due(self) -> datetime:
        return export_time(self.stopped.played_on, self.following.lock_date)


@dataclass(frozen=True)
class Base:
    """The commit that is checked out, which is what a run scores with.

    files has the sha256 of each file that a lock fixes by itself, or None for one
    that the commit does not have. candidate is the record that a lock taken here
    would have.
    """

    commit: str
    package: Package
    engine: EngineRecord
    plan: CyclePlan
    candidate: EngineLock | None
    files: Mapping[str, str | None]
    hashes: frozenset[str]


@dataclass(frozen=True)
class Running:
    """The package and the engine that run, once they are the ones that a commit holds."""

    package: Package
    engine: EngineRecord
    hashes: frozenset[str]


def read_running(top: Path, commit: str) -> Running:
    """What runs, and the hash list of the commit. Raises when the commit holds something else."""
    # Never from the checkout, where git can be told to ignore a change.
    files = files_at(top, commit, _RELEASE_FILE, _UV_LOCK, _HASHES)
    package = package_at(top, commit)
    if running_package() != package:
        raise ScoreError(
            f"the running package is not the one at {commit}. Run open-eval from this checkout, "
            "after uv sync"
        )
    if _HASHES not in files:
        raise MissingHashListError(f"there is no hash list at {_HASHES} in commit {commit}")
    for name in (_RELEASE_FILE, _UV_LOCK):
        if name not in files:
            raise ScoreError(f"commit {commit} has no {name}")
    release = parse_release(files[_RELEASE_FILE], _RELEASE_FILE)
    engine = check_engine_against(release, files[_UV_LOCK], _UV_LOCK)
    return Running(package, engine, parse_hashes(files[_HASHES], _HASHES))


def read_locks(top: Path, refs: Mapping[str, str], store: Records, cycle: int) -> CycleLocks:
    """The locks of a cycle that has ended. Raises ScoreError when it cannot be scored yet."""
    names = CycleNames(cycle)
    if names.lock_tag not in refs:
        raise ScoreError(f"cycle {cycle} is not locked on origin, so there is nothing to score")
    for one in (cycle, cycle + 1):
        _check_uncorrected(refs, CycleNames(one))
    counts = read_runs(store, cycle)
    if not counts or counts[-1].stop is None:
        raise ScoreError(f"cycle {cycle} has no stopping date yet. Run the weekly count until then")
    if CycleNames(cycle + 1).lock_tag not in refs:
        raise ScoreError(
            f"cycle {cycle + 1} is not locked on origin, and the export day of cycle {cycle} "
            "depends on that lock"
        )
    lock = _read_lock(top, refs, store, cycle)
    following = _read_lock(top, refs, store, cycle + 1)
    if following.previous is None or following.previous != counts[-1].stop:
        raise ScoreError(
            f"the lock of cycle {cycle + 1} and the last count of cycle {cycle} do not have the "
            f"same stopping date. One of the two in {store.root} was changed"
        )
    previous = _read_lock(top, refs, store, cycle - 1) if cycle > 1 else None
    older = _older_windows(top, refs, store, previous)
    return CycleLocks(
        commit=refs[names.lock_tag],
        lock=lock,
        following=following,
        previous=previous,
        stopped=following.previous,
        missed_mondays=counts[-1].missed_mondays,
        # Only comparisons in the report read that lock, so a correction refuses nothing here.
        previous_corrected=_corrected_tags(refs, CycleNames(cycle - 1)),
        older_windows=tuple(older.values()),
        windows_left_out=tuple(
            one for one in range(1, 0 if previous is None else previous.cycle) if one not in older
        ),
    )


def _older_windows(
    top: Path, refs: Mapping[str, str], store: Records, previous: LockRecord | None
) -> dict[int, OlderWindow]:
    """The windows before the previous cycle's, by cycle, without those that no record gives.

    Each lock fixes the start of its own window and the stop of the one before.
    """
    if previous is None:
        return {}
    locks = [_read_old_lock(top, refs, store, one) for one in range(1, previous.cycle)]
    return {
        lock.cycle: OlderWindow(lock.cycle, lock.window_start, following.previous.played_on)
        for lock, following in pairwise([*locks, previous])
        if lock is not None and following is not None and following.previous is not None
    }


def _read_old_lock(
    top: Path, refs: Mapping[str, str], store: Records, cycle: int
) -> LockRecord | None:
    """The lock of a cycle long ago. Only a comparison needs it, so its loss stops no score."""
    try:
        return _read_lock(top, refs, store, cycle)
    except (RecordsError, JsonError, ScoreError):
        return None


def _corrected_tags(refs: Mapping[str, str], names: CycleNames) -> tuple[str, ...]:
    """The tags on origin that correct a lock, in the order of their numbers."""
    found = [name for name in refs if name.startswith(f"{names.lock_tag}-")]
    ordered = sorted(found, key=lambda name: (len(name), name))
    return tuple(name.removeprefix("refs/tags/") for name in ordered)


def _check_uncorrected(refs: Mapping[str, str], names: CycleNames) -> None:
    corrected = _corrected_tags(refs, names)
    if corrected:
        raise ScoreError(
            f"origin has the corrected lock {corrected[0]}, which this version cannot read"
        )


def _read_lock(top: Path, refs: Mapping[str, str], store: Records, cycle: int) -> LockRecord:
    names = CycleNames(cycle)
    if names.lock_tag not in refs:
        raise ScoreError(f"cycle {cycle} is not locked on origin")
    record = decode(LockRecord, store.lock(cycle))
    fetch(top, names.lock_tag)
    name = f"{names.folder}/lock.md"
    if files_at(top, refs[names.lock_tag], name) != {name: render_lock(record).encode()}:
        raise ScoreError(
            f"the lock record of cycle {cycle} in {store.root} does not match {name} of the tag "
            f"cycle-{names.label}-lock"
        )
    return record


def read_base(top: Path, names: CycleNames, wheel: Path | None) -> Base:
    """The commit at HEAD, once the package and the engine that run are the ones it holds."""
    commit = git(top, "rev-parse", "HEAD").decode().strip()
    plan_file, cycle_json = (f"{names.folder}/{name}" for name in ("plan.md", "cycle.json"))
    fixed = (METHOD_FILE, plan_file, cycle_json, _RELEASE_FILE)
    files = files_at(top, commit, *fixed)
    for name in (plan_file, cycle_json):
        if name not in files:
            raise ScoreError(
                f"the commit that is checked out has no {name}. Check out the tag "
                f"cycle-{names.label}-lock, or for a deviation a commit that has the cycle's plan"
            )
    running = read_running(top, commit)
    package, engine = running.package, running.engine
    try:
        plan = parse_cycle_plan(files[cycle_json], names.cycle)
        if plan.candidate is not None:
            check_candidate_rule(plan.candidate, plan.rule)
    except CyclePlanError as error:
        raise ScoreError(f"{cycle_json}: {error}") from None
    if wheel is not None and not isinstance(plan.candidate, EngineCandidate):
        raise ScoreError("the plan has no engine candidate, so it takes no --candidate-wheel")
    return Base(
        commit=commit,
        package=package,
        engine=engine,
        plan=plan,
        candidate=_candidate_record(plan.candidate, engine, package, wheel),
        files={name: _sha256(files.get(name)) for name in fixed},
        hashes=running.hashes,
    )


def _sha256(data: bytes | None) -> str | None:
    return None if data is None else hashlib.sha256(data).hexdigest()


def _candidate_record(
    candidate: Candidate | None, engine: EngineRecord, package: Package, wheel: Path | None
) -> EngineLock | None:
    if candidate is None:
        return None
    if isinstance(candidate, InRepositoryCandidate):
        # The lock refuses a package that is not the plan's. Here that is a difference to
        # report, because a deviation can run a candidate whose code had to be fixed.
        planned = Package(candidate.package_version, candidate.package_sha256)
        found = candidate_lock(candidate, engine, planned, wheel)
        return replace(found, version=package.version, package_sha256=package.sha256)
    return candidate_lock(candidate, engine, package, wheel)


def differences(base: Base, lock: LockRecord) -> tuple[str, ...]:
    """What the commit that runs has in another form than the lock fixed it, in words."""
    folder = CycleNames(lock.cycle).folder
    locked = {
        METHOD_FILE: lock.method_sha256,
        f"{folder}/plan.md": lock.plan_sha256,
        f"{folder}/cycle.json": lock.cycle_json_sha256,
        _RELEASE_FILE: lock.release_json_sha256,
        f"{PACKAGE_FOLDER}/": lock.package_sha256,
    }
    now = {**base.files, f"{PACKAGE_FOLDER}/": base.package.sha256}
    return (
        *(
            f"{name}: the sha256 is {now[name] or 'missing, with the file'}, not {digest}"
            for name, digest in locked.items()
            if now[name] != digest
        ),
        *_engine_differences("the locked release", release_lock(base.engine), lock.locked_release),
        *_engine_differences("the candidate", base.candidate, lock.candidate),
    )


def _engine_differences(
    name: str, now: EngineLock | None, locked: EngineLock | None
) -> Iterator[str]:
    if now is None or locked is None:
        if now is not locked:
            yield f"{name}: there is {'none' if now is None else 'one'} in the plan that runs"
        return
    for field in fields(EngineLock):
        ran, fixed = getattr(now, field.name), getattr(locked, field.name)
        if ran != fixed:
            yield f"{name}: {field.name} is {ran or 'none'}, not {fixed or 'none'}"


def changes_between(top: Path, earlier: LockRecord | None, lock: LockRecord) -> tuple[str, ...]:
    """The short ids of the commits between two locks that touched the method or the code."""
    if earlier is None:
        return ()
    listed = git(
        top,
        "rev-list",
        "--abbrev-commit",
        f"{earlier.commit}..{lock.commit}",
        "--",
        METHOD_FILE,
        PACKAGE_FOLDER,
    )
    return tuple(listed.decode().split())


def published_deviations(
    top: Path, refs: Mapping[str, str], main_files: Mapping[str, bytes], names: CycleNames
) -> Iterator[tuple[int, dict[str, bytes]]]:
    """The number and the files of each deviation that main or a branch has, by short names.

    One that is only on a branch of this repository can still be published.
    """
    for number in sorted(deviation_numbers(top, refs, main_files, names)):
        folder, branch = f"{names.folder}/deviation-{number}/", names.deviation_branch(number)
        places = [main_files] if any(name.startswith(folder) for name in main_files) else []
        if branch in refs:
            fetch(top, branch)
            places.append(files_at(top, refs[branch], folder))
        if git(top, "for-each-ref", branch):
            places.append(files_at(top, branch, folder))
        for place in places:
            yield (
                number,
                {
                    name.removeprefix(folder): data
                    for name, data in place.items()
                    if name.startswith(folder)
                },
            )


def deviation_numbers(
    top: Path, refs: Mapping[str, str], main_files: Mapping[str, bytes], names: CycleNames
) -> set[int]:
    """The deviations of a cycle that main, origin's branches or this repository's have."""
    local = git(top, "for-each-ref", "--format=%(refname)", names.deviation_branch("*"))
    prefix = re.escape(names.deviation_branch(""))
    branches = (re.fullmatch(f"{prefix}([0-9]+)", one) for one in (*refs, *local.decode().split()))
    folders = (
        re.match(f"{re.escape(names.folder)}/deviation-([0-9]+)/", one) for one in main_files
    )
    return {int(found[1]) for found in (*branches, *folders) if found}
