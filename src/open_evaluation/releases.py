# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which release is current, and which release a candidate would ship.

METHOD.md section 9, "Ship guarantees". The public record of every decided ship is
a tag on the remote, so each machine sees the same ones.
"""

import re
from collections.abc import Mapping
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
    for name, commit in refs.items():
        tag = _SCORE_TAG.fullmatch(name)
        if tag is None:
            continue
        cycle = int(tag[2])
        if cycle < 1 or tag[2] != cycle_label(cycle):
            raise ReleasesError(f"the tag {tag[1]} on origin is not named as a score names it")
        fetch(top, name)
        found[cycle] = _read_scored(top, tag[1], cycle, commit)
    return dict(sorted(found.items()))


def _read_scored(top: Path, tag: str, cycle: int, commit: str) -> ScoredCycle:
    [_, *parents] = git(top, "rev-list", "--parents", "-n", "1", commit).decode().split()
    if len(parents) != 1:
        raise ReleasesError(f"the commit of the tag {tag} on origin does not have one parent")
    name = f"cycles/{cycle_label(cycle)}/{SCORE_FILE}"
    data = files_at(top, commit, name).get(name)
    if data is None:
        raise ReleasesError(f"the tag {tag} on origin has no {name}")
    try:
        return ScoredCycle(commit, parents[0], parse_score_record(data, cycle))
    except ScoreRecordError as error:
        raise ReleasesError(f"the tag {tag} on origin has no valid record: {error}") from None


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
            return Release(
                engine_version=candidate.engine_version,
                wheel_sha256=candidate.wheel_sha256,
                parameter_set=candidate.parameter_set,
                parameter_fingerprint=candidate.parameter_fingerprint,
            )
        case _:
            return None


def _was_published(candidate: EngineCandidate, lock: LockRecord, index: PackageIndex) -> bool:
    if not _FINAL_VERSION.fullmatch(candidate.engine_version):
        return False
    return any(
        wheel.sha256 == candidate.wheel_sha256
        and not wheel.withdrawn
        and wheel.uploaded_at <= lock.locked_at
        for wheel in index(candidate.engine_version) or ()
    )
