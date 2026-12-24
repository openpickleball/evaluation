# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which release is current, and which release a candidate would ship.

METHOD.md section 9, "Ship guarantees". The public record of every decided ship is
a tag on the remote, so each machine sees the same ones.
"""

import os
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from . import OpenEvalError
from .commits import fetch
from .cycle_plan import Candidate, EngineCandidate, ParametersCandidate, cycle_label
from .lock_record import LockRecord
from .package_index import PackageIndex
from .paths import git
from .release import Release, ReleaseFileError, parse_release, same_release
from .score_record import SCORE_FILE, ScoreRecord, ScoreRecordError, parse_score_record
from .source import files_at

RELEASE_FILE = "release.json"
_SCORE_TAG = re.compile("refs/tags/(cycle-([0-9]+)-score)")
_ON_ORIGIN = " on origin"
# Digits and dots only: no pre-release, post-release, development or local part.
_FINAL_VERSION = re.compile(r"[0-9]+(\.[0-9]+)*")


class ReleasesError(OpenEvalError):
    """The score records on the remote cannot be read, so the current release is not known."""


@dataclass(frozen=True)
class ScoredCycle:
    """A cycle's score record, the commit that its tag names, and that commit's parent."""

    commit: str
    parent: str
    record: ScoreRecord


def read_score_records(top: Path, refs: Mapping[str, str]) -> dict[int, ScoredCycle]:
    """The score record of every score tag among these refs of the remote, in cycle order.

    refs has the commit of each ref, as commits.remote_refs gives them. No local
    tag is made. A tag without a valid record is an error: its cycle could have
    decided a ship.
    """
    found = {}
    for cycle, name, commit in _score_tags(refs, _ON_ORIGIN):
        fetch(top, name)
        found[cycle] = _read_scored(top, cycle, commit, _ON_ORIGIN)
    return dict(sorted(found.items()))


def local_score_records(top: Path, cycle: int | None = None) -> dict[int, ScoredCycle]:
    """read_score_records for the tags of this repository, or for the one of a cycle.

    Nothing is asked of the remote. CI fetches every tag before it checks.
    """
    label = "*" if cycle is None else cycle_label(cycle)
    listed = git(
        top,
        "for-each-ref",
        "--format=%(refname) %(objectname) %(*objectname)",
        f"refs/tags/cycle-{label}-score",
    )
    # An annotated tag has the id of its commit too, and it is the last one.
    lines = (line.split() for line in os.fsdecode(listed).splitlines())
    refs = {name: ids[-1] for name, *ids in lines}
    found = {one: _read_scored(top, one, commit, "") for one, _, commit in _score_tags(refs, "")}
    return dict(sorted(found.items()))


def _score_tags(refs: Mapping[str, str], where: str) -> Iterator[tuple[int, str, str]]:
    """The cycle, the ref and the commit of every score tag. where is for a message."""
    for name, commit in refs.items():
        tag = _SCORE_TAG.fullmatch(name)
        if tag is None:
            continue
        cycle = int(tag[2])
        if cycle < 1 or tag[2] != cycle_label(cycle):
            raise ReleasesError(f"the tag {tag[1]}{where} is not named as a score names it")
        yield cycle, name, commit


def _read_scored(top: Path, cycle: int, commit: str, where: str) -> ScoredCycle:
    tag = f"the tag cycle-{cycle_label(cycle)}-score{where}"
    if git(top, "cat-file", "-t", commit).strip() != b"commit":
        raise ReleasesError(f"{tag} does not name a commit")
    [_, *parents] = git(top, "rev-list", "--parents", "-n", "1", commit).decode().split()
    if len(parents) != 1:
        raise ReleasesError(f"the commit of {tag} does not have one parent")
    name = f"cycles/{cycle_label(cycle)}/{SCORE_FILE}"
    data = files_at(top, commit, name).get(name)
    if data is None:
        raise ReleasesError(f"{tag} has no {name}")
    try:
        return ScoredCycle(commit, parents[0], parse_score_record(data, cycle))
    except ScoreRecordError as error:
        raise ReleasesError(f"{tag} has no valid record: {error}") from None


def unmerged_ships(
    top: Path, main_commit: str, records: Mapping[int, ScoredCycle]
) -> tuple[int, ...]:
    """The cycles whose ship is decided and whose release main never took up.

    main_commit must be in this repository, so main is fetched before.
    """
    return tuple(
        cycle
        for cycle, scored in records.items()
        if scored.record.ship is not None
        and not _was_merged(top, scored.parent, main_commit, scored.record.ship)
    )


def _was_merged(top: Path, parent: str, main_commit: str, ship: Release) -> bool:
    """Whether main held the release at any time after the record's parent.

    Only main's own steps count: the first parents, which a merge commit and a
    squash both are. A later release over it does not undo a merge.
    """
    listed = git(top, "rev-list", "--first-parent", "--reverse", f"{parent}..{main_commit}")
    return any(_holds(top, commit, ship) for commit in listed.decode().split())


def _holds(top: Path, commit: str, ship: Release) -> bool:
    try:
        return same_release(_release_at(top, commit), ship)
    # An old commit can have a file that is not valid. That is not this release.
    except ReleaseFileError:
        return False


def current_release(top: Path, main_commit: str) -> Release:
    """The release that main has, which is the current one once no ship is unmerged."""
    return _release_at(top, main_commit)


def _release_at(top: Path, commit: str) -> Release:
    data = files_at(top, commit, RELEASE_FILE).get(RELEASE_FILE)
    where = f"{RELEASE_FILE} in commit {commit}"
    if data is None:
        raise ReleaseFileError(f"there is no {where}")
    return parse_release(data, where)


def is_final(version: str) -> bool:
    """Whether this is the version number of a final release, and not of an early one."""
    return _FINAL_VERSION.fullmatch(version) is not None


def shipping_release(
    candidate: Candidate | None, lock: LockRecord, index: PackageIndex
) -> Release | None:
    """The release that the candidate would ship, or None when it cannot ship directly.

    That needs a published engine with a published parameter set, as it was at the
    lock. The index is asked only when its answer decides.
    """
    match candidate:
        case ParametersCandidate(parameters=None):
            locked = lock.locked_release
            return Release(
                engine_version=locked.version,
                wheel_sha256=locked.wheel_sha256,
                parameter_set=candidate.parameter_set,
                parameter_fingerprint=candidate.parameter_fingerprint,
            )
        case EngineCandidate(parameters=None) if _was_published(candidate, lock, index):
            return candidate.release
        case _:
            return None


def _was_published(candidate: EngineCandidate, lock: LockRecord, index: PackageIndex) -> bool:
    if not is_final(candidate.engine_version):
        return False
    return any(
        wheel.sha256 == candidate.wheel_sha256
        and not wheel.withdrawn
        and wheel.uploaded_at <= lock.locked_at
        for wheel in index(candidate.engine_version) or ()
    )
