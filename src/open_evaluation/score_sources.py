# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a score starts from: the public locks, the commit that runs, and what differs.

A lock is what its tag on origin holds. The private record beside it has more
fields, so it is used only once it gives the public file again, byte for byte. The
same holds for every correction of it, and the last one is what a score uses.
"""

import hashlib
import re
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from datetime import date, datetime
from itertools import pairwise
from pathlib import Path

from . import OpenEvalError
from .candidate import (
    candidate_lock,
    check_approved_moves,
    check_candidate_rule,
    check_caps_known,
    check_fitted_value,
    is_stale,
    release_lock,
)
from .commits import adds_only, fetch, parents_of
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
from .lock_correction import (
    CorrectedLock,
    CorrectionError,
    correction_file,
    correction_tag,
    parse_correction,
    read_lock,
    render_correction,
)
from .lock_record import EngineLock, LockRecord, render_lock
from .paths import GitError, git
from .records import Records, RecordsError
from .release import EngineRecord, check_engine_against, parse_release
from .source import PACKAGE_FOLDER, Package, files_at, package_at, running_package
from .terms import HASH_LIST, MissingHashListError, parse_hashes
from .typed_json import JsonError
from .window import Stop

MAIN = "refs/heads/main"
METHOD_FILE = "METHOD.md"
RELEASE_FILE = "release.json"
_UV_LOCK = "uv.lock"
_HASHES = HASH_LIST.as_posix()


class ScoreError(OpenEvalError):
    """The cycle cannot be scored, or not in this way."""


class CorrectedLockError(ScoreError):
    """The corrections of a lock on origin and in the records are not one right chain."""

    def __init__(self, tag: str, why: str, *, place: str = "origin") -> None:
        super().__init__(
            f"{place} has the corrected lock {tag}, which this version cannot read: {why}"
        )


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

    def correction_tag(self, number: int) -> str:
        return f"refs/tags/{correction_tag(self.cycle, number)}"

    def correction_branch(self, number: int) -> str:
        return f"refs/heads/lock/cycle-{self.label}-r{number}"

    def deviation_branch(self, number: int | str) -> str:
        return f"{self.branch}-deviation-{number}"


@dataclass(frozen=True)
class OlderWindow:
    """The window of an earlier cycle, both days included."""

    cycle: int
    start: date
    stop: date


@dataclass(frozen=True)
class LockChain:
    """The lock of a cycle with its corrections, as origin and the records both have them.

    tagged is the commit that the last tag names. taken_from is the parent of the lock's own
    commit, which the hashes of the lock cover.
    """

    original: LockRecord
    tagged: str
    taken_from: str
    corrections: tuple[CorrectedLock, ...] = ()

    @property
    def in_force(self) -> LockRecord:
        return self.corrections[-1].correction.lock if self.corrections else self.original


@dataclass(frozen=True)
class UntaggedCorrection:
    """A finished correction of the private records whose tag origin does not have."""

    cycle: int
    tag: str


@dataclass(frozen=True)
class CycleLocks:
    """The locks around a cycle. commit is the one that its own lock tag names.

    Each lock record is the last correction, where there is one. taken_from is the commit
    before commit, and previous_taken_from that of the cycle before. The cycle before is the
    last one that was not declared "locked late". missed_mondays are those of the cycle's
    weekly counts, up to the last one. older_windows are the windows of the cycles before the
    previous one, oldest first, and windows_left_out those of these cycles whose days no
    usable lock record gives.

    corrections are those of this cycle's lock and of every earlier one, by cycle and
    number. unread_corrections are the tags of the earlier cycles whose corrections this
    machine cannot use. When those of the previous cycle are among them, previous is its
    original record, and previous_corrected has their tags. untagged_corrections are those of
    earlier cycles that only the private records have. They are kept apart, because nobody can
    find a tag that origin does not have.
    """

    commit: str
    taken_from: str
    lock: LockRecord
    following: LockRecord
    previous: LockRecord | None
    previous_taken_from: str | None
    stopped: Stop
    missed_mondays: tuple[date, ...]
    older_windows: tuple[OlderWindow, ...]
    previous_corrected: tuple[str, ...] = ()
    windows_left_out: tuple[int, ...] = ()
    corrections: tuple[CorrectedLock, ...] = ()
    unread_corrections: tuple[str, ...] = ()
    untagged_corrections: tuple[UntaggedCorrection, ...] = ()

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
    files = files_at(top, commit, RELEASE_FILE, _UV_LOCK, _HASHES)
    package = package_at(top, commit)
    if running_package() != package:
        raise ScoreError(
            f"the running package is not the one at {commit}. Run open-eval from this checkout, "
            "after uv sync"
        )
    if _HASHES not in files:
        raise MissingHashListError(f"there is no hash list at {_HASHES} in commit {commit}")
    for name in (RELEASE_FILE, _UV_LOCK):
        if name not in files:
            raise ScoreError(f"commit {commit} has no {name}")
    release = parse_release(files[RELEASE_FILE], RELEASE_FILE)
    engine = check_engine_against(release, files[_UV_LOCK], _UV_LOCK)
    return Running(package, engine, parse_hashes(files[_HASHES], _HASHES))


def previous_cycle(cycle: int, late: Collection[int]) -> int | None:
    """The last cycle before this one whose lock counts. late are those declared too late."""
    return max((one for one in range(1, cycle) if one not in late), default=None)


def first_counting(cycle: int, late: Collection[int]) -> int | None:
    """The first cycle before this one whose lock counts."""
    return next((one for one in range(1, cycle) if one not in late), None)


def read_locks(
    top: Path,
    refs: Mapping[str, str],
    store: Records,
    cycle: int,
    late: Collection[int] = (),
) -> CycleLocks:
    """The locks of a cycle that has ended. Raises ScoreError when it cannot be scored yet.

    late are the cycles that were declared "locked late". The window of one is no window.
    """
    names = CycleNames(cycle)
    if names.lock_tag not in refs:
        raise ScoreError(f"cycle {cycle} is not locked on origin, so there is nothing to score")
    counts = read_runs(store, cycle)
    if not counts or counts[-1].stop is None:
        raise ScoreError(f"cycle {cycle} has no stopping date yet. Run the weekly count until then")
    if CycleNames(cycle + 1).lock_tag not in refs:
        raise ScoreError(
            f"cycle {cycle + 1} is not locked on origin, and the export day of cycle {cycle} "
            "depends on that lock"
        )
    own = read_chain(top, refs, store, cycle)
    following = read_chain(top, refs, store, cycle + 1).in_force
    if following.previous is None or following.previous != counts[-1].stop:
        raise ScoreError(
            f"the lock of cycle {cycle + 1} and the last count of cycle {cycle} do not have the "
            f"same stopping date. One of the two in {store.root} was changed"
        )
    before = previous_cycle(cycle, late)
    earlier = {
        one: (_read_usable if one == before else _read_old_chain)(top, refs, store, one)
        for one in range(1, cycle)
    }
    chains = {**{one: chain for one, (chain, _) in earlier.items()}, cycle: own}
    _check_taken_over(chains, late)
    counting = [one for one in earlier if one not in late]
    previous = None if before is None else chains[before]
    windows = _older_windows([chains[one] for one in counting])
    return CycleLocks(
        commit=refs[names.lock_tag],
        taken_from=own.taken_from,
        lock=own.in_force,
        following=following,
        previous=None if previous is None else previous.in_force,
        previous_taken_from=None if previous is None else previous.taken_from,
        stopped=following.previous,
        missed_mondays=counts[-1].missed_mondays,
        older_windows=tuple(windows.values()),
        previous_corrected=() if before is None else earlier[before][1],
        windows_left_out=tuple(one for one in counting[:-1] if one not in windows),
        corrections=tuple(
            step for chain in chains.values() if chain is not None for step in chain.corrections
        ),
        unread_corrections=tuple(tag for _, tags in earlier.values() for tag in tags),
        untagged_corrections=tuple(
            one for number in earlier for one in _untagged(refs, store, number, number == before)
        ),
    )


def _check_taken_over(chains: Mapping[int, LockChain | None], late: Collection[int]) -> None:
    """Refuse a cycle declared "locked late" when the next lock goes by a count of its window.

    A lock that takes the place of a late one keeps the stop that the late one had. So one with
    another stop shows that the cycle was counted as any other, and its window was used.
    """
    for cycle in sorted(one for one in late if one in chains):
        own, following = chains[cycle], chains[cycle + 1]
        if own is None or following is None:
            continue
        if own.original.previous != following.original.previous:
            raise ScoreError(
                f'the records contradict each other: cycle {cycle} is declared "locked late", and '
                f"the lock of cycle {cycle + 1} does not have the stopping date that the lock of "
                f"cycle {cycle} had, so it went by a count of that cycle. Ask the maintainer"
            )


def _older_windows(counting: Sequence[LockChain | None]) -> dict[int, OlderWindow]:
    """The windows before the previous cycle's, by cycle, without those that no record gives.

    counting are the locks before this cycle's that count, and the last is the previous one.
    Each lock fixes the start of its own window and the stop of the one before.
    """
    locks = [None if chain is None else chain.in_force for chain in counting]
    return {
        lock.cycle: OlderWindow(lock.cycle, lock.window_start, following.previous.played_on)
        for lock, following in pairwise(locks)
        if lock is not None and following is not None and following.previous is not None
    }


def _read_old_chain(
    top: Path, refs: Mapping[str, str], store: Records, cycle: int
) -> tuple[LockChain | None, tuple[str, ...]]:
    """_read_usable for a cycle long ago. Only a comparison needs it, so its loss stops no score."""
    try:
        return _read_usable(top, refs, store, cycle)
    except (RecordsError, JsonError, ScoreError):
        return None, _corrected_tags(refs, CycleNames(cycle))


def _read_usable(
    top: Path, refs: Mapping[str, str], store: Records, cycle: int
) -> tuple[LockChain, tuple[str, ...]]:
    """The lock of an earlier cycle, and its correction tags on origin when they are not usable.

    The report only compares with that lock, so a wrong correction refuses nothing here. The
    original record then stands in.
    """
    original = _read_original(top, refs, store, cycle)
    try:
        return _with_corrections(top, refs, store, original), ()
    except CorrectedLockError:
        return original, _corrected_tags(refs, CycleNames(cycle))


def _untagged(
    refs: Mapping[str, str], store: Records, cycle: int, is_previous: bool
) -> tuple[UntaggedCorrection, ...]:
    names = CycleNames(cycle)
    try:
        corrections = store.corrections(cycle)
    except RecordsError:
        if is_previous:
            raise
        # Of a cycle long ago. The report already says that its window was left out.
        return ()
    return tuple(
        UntaggedCorrection(cycle, correction_tag(cycle, number))
        for number in corrections
        if names.correction_tag(number) not in refs
    )


def _corrected_tags(refs: Mapping[str, str], names: CycleNames) -> tuple[str, ...]:
    """The tags on origin that correct a lock, in the order of their numbers."""
    found = [name for name in refs if name.startswith(f"{names.lock_tag}-")]
    ordered = sorted(found, key=lambda name: (len(name), name))
    return tuple(name.removeprefix("refs/tags/") for name in ordered)


def read_chain(top: Path, refs: Mapping[str, str], store: Records, cycle: int) -> LockChain:
    """The lock of a cycle and every correction of it, each one checked against origin.

    An unfinished private record counts once its commit is public, and never before that.
    Raises CorrectedLockError when the corrections are not right in every part.
    """
    return _with_corrections(top, refs, store, _read_original(top, refs, store, cycle))


def _with_corrections(
    top: Path, refs: Mapping[str, str], store: Records, chain: LockChain
) -> LockChain:
    cycle = chain.original.cycle
    names = CycleNames(cycle)
    kept = store.corrections(cycle)
    tags = _corrected_tags(refs, names)
    for number, tag in enumerate(tags, start=1):
        if tag != correction_tag(cycle, number):
            raise CorrectedLockError(tag, f"the next one must be {correction_tag(cycle, number)}")
        commit = refs[names.correction_tag(number)]
        data = store.correction_at(cycle, number, commit)
        if data is None:
            raise CorrectedLockError(tag, f"{store.root} has no record of it")
        # Outside the try, because a remote that does not answer shows nothing about the chain.
        fetch(top, names.correction_tag(number))
        try:
            chain = _next_step(top, commit, data, chain)
        except (CorrectionError, JsonError, GitError) as error:
            raise CorrectedLockError(tag, str(error)) from error
    for number in kept:
        if number > len(tags):
            raise CorrectedLockError(
                correction_tag(cycle, number), "origin has no such tag", place=str(store.root)
            )
    return chain


def _next_step(top: Path, commit: str, data: bytes, chain: LockChain) -> LockChain:
    """The chain with one correction more. Raises CorrectionError when any part of it is wrong."""
    number, before = len(chain.corrections) + 1, chain.in_force
    correction = parse_correction(data, number, chain.original, before)
    cycle = correction.cycle
    earlier, name = correction_tag(cycle, number - 1), correction_file(cycle, number)
    if parents_of(top, commit) != [chain.tagged]:
        raise CorrectionError(f"its commit does not stand on that of {earlier} alone")
    if correction.corrects != chain.tagged:
        raise CorrectionError(f"its record does not name the commit of {earlier}")
    if not adds_only(top, chain.tagged, commit, name):
        raise CorrectionError(f"its commit does more than to add the file {name}")
    if files_at(top, commit, name)[name] != render_correction(correction, before).encode():
        raise CorrectionError(f"its private record does not give {name} again")
    step = CorrectedLock(correction, before)
    return replace(chain, tagged=commit, corrections=(*chain.corrections, step))


def _read_original(top: Path, refs: Mapping[str, str], store: Records, cycle: int) -> LockChain:
    """The lock itself, once its private record gives the public file again."""
    return read_public_lock(top, refs, store, read_lock(store, cycle))


def planned_at(top: Path, locked: str, cycle: int) -> str:
    """The commit that has the plan of a cycle as it was merged. locked is that of its lock tag.

    A lock puts the standard plan in a commit of its own, on what was merged.
    """
    name = f"{CycleNames(cycle).folder}/cycle.json"
    if not parse_cycle_plan(files_at(top, locked, name)[name], cycle).standard_plan:
        return locked
    return parents_of(top, parents_of(top, locked)[0])[0]


def read_public_lock(
    top: Path, refs: Mapping[str, str], store: Records, record: LockRecord
) -> LockChain:
    """The lock on origin without its corrections, once this private record gives its file."""
    cycle = record.cycle
    names = CycleNames(cycle)
    if names.lock_tag not in refs:
        raise ScoreError(f"cycle {cycle} is not locked on origin")
    fetch(top, names.lock_tag)
    name = f"{names.folder}/lock.md"
    if files_at(top, refs[names.lock_tag], name) != {name: render_lock(record).encode()}:
        raise ScoreError(
            f"the lock record of cycle {cycle} in {store.root} does not match {name} of the tag "
            f"cycle-{names.label}-lock"
        )
    parents = parents_of(top, refs[names.lock_tag])
    if len(parents) != 1:
        raise ScoreError(f"the commit of the tag cycle-{names.label}-lock does not have one parent")
    return LockChain(original=record, tagged=refs[names.lock_tag], taken_from=parents[0])


def read_base(top: Path, names: CycleNames, wheel: Path | None) -> Base:
    """The commit at HEAD, once the package and the engine that run are the ones it holds."""
    commit = git(top, "rev-parse", "HEAD").decode().strip()
    plan_file, cycle_json = (f"{names.folder}/{name}" for name in ("plan.md", "cycle.json"))
    fixed = (METHOD_FILE, plan_file, cycle_json, RELEASE_FILE)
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
            check_fitted_value(plan)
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


def with_locked_moves(top: Path, names: CycleNames, base: Base, locks: CycleLocks) -> Base:
    """The same base, with the approved moves of the plan that the lock's commit holds.

    Only these were approved before the lock (METHOD.md section 10). A deviation can run on a
    commit whose cycle.json has got another list since. That list is not used, and it has to fit
    the release that runs, unless the plan was made for another one.

    The change caps are those of the release in the lock, whatever release runs. So this raises
    ScoreError when this package has no copy of them and the plan needs them.
    """
    cycle_json, release = f"{names.folder}/cycle.json", base.engine.release
    try:
        check_caps_known(base.plan.rule, locks.lock.locked_release.version)
    except CyclePlanError as error:
        raise ScoreError(str(error)) from None
    if base.plan.approved_moves and not is_stale(base.plan.candidate, release):
        called = "the locked release"
        if release_lock(base.engine) != locks.lock.locked_release:
            called = f"the release that runs, {release.engine_version} ({release.parameter_set})"
        try:
            check_approved_moves(base.plan.approved_moves, base.plan.candidate, release, called)
        except CyclePlanError as error:
            raise ScoreError(f"{cycle_json}: {error}") from None
    try:
        plan = parse_cycle_plan(files_at(top, locks.commit, cycle_json)[cycle_json], names.cycle)
    except CyclePlanError as error:
        raise ScoreError(f"{cycle_json} of the lock: {error}") from None
    return replace(base, plan=replace(base.plan, approved_moves=plan.approved_moves))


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
        RELEASE_FILE: lock.release_json_sha256,
        f"{PACKAGE_FOLDER}/": lock.package_sha256,
    }
    now = {**base.files, f"{PACKAGE_FOLDER}/": base.package.sha256}
    plan = {
        "rule": (base.plan.rule, lock.rule),
        "standard_plan_reason": (base.plan.standard_plan_reason, lock.standard_plan_reason),
    }
    return (
        *(
            f"{name}: the sha256 is {now[name] or 'missing, with the file'}, not {digest}"
            for name, digest in locked.items()
            if now[name] != digest
        ),
        *(
            f"the plan: {name} is {ran or 'none'}, not {fixed or 'none'}"
            for name, (ran, fixed) in plan.items()
            if ran != fixed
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


def changes_between(top: Path, locks: CycleLocks) -> tuple[str, ...]:
    """The short ids of the commits since the previous lock that touched the method or the code.

    The tags give both ends, because a wrong record can name a commit that is nowhere.
    """
    if locks.previous_taken_from is None:
        return ()
    listed = git(
        top,
        "rev-list",
        "--abbrev-commit",
        f"{locks.previous_taken_from}..{locks.taken_from}",
        "--",
        METHOD_FILE,
        PACKAGE_FOLDER,
    )
    return tuple(listed.decode().split())


def public_deviations(on_main: Iterable[str], names: CycleNames) -> frozenset[int]:
    """The numbers of the deviations of a cycle whose report is among these files of main."""
    report = re.compile(f"{re.escape(names.folder)}/deviation-([1-9][0-9]*)/report\\.md")
    return frozenset(int(found[1]) for found in map(report.fullmatch, on_main) if found)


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
