# SPDX-License-Identifier: AGPL-3.0-or-later
"""Show that a published engine release repeats the predictions of an evidence candidate.

METHOD.md section 9, "Evidence for an engine change": such a release can ship by a
pull request, without a new cycle.
"""

from dataclasses import dataclass
from typing import NoReturn

from . import OpenEvalError
from .release import Release, same_release
from .releases import ScoredCycle, is_final
from .typed_json import JsonError, load, read

ENGINE_RELEASE_FILE = "engine-release.json"
FORMAT = 1
TOLERANCE = 1e-12


class EngineReleaseError(OpenEvalError):
    """The release cannot ship this way, or the check of it cannot be made here."""


@dataclass(frozen=True)
class EngineReleaseRecord:
    """The public engine-release.json of a check that passed.

    score_commit is the commit of the cycle's score tag, and matches the number that
    both sides predicted.
    """

    format: int
    cycle: int
    release: Release
    score_commit: str
    data_version: str
    matches: int
    largest_difference: float


def parse_engine_release(data: bytes, cycle: int) -> EngineReleaseRecord:
    """The record in the engine-release.json of this cycle, once it shows a pass."""
    try:
        found = load(data)
        # Another format has other fields, so it is named before they are looked at.
        if found.get("format", FORMAT) != FORMAT:
            _refuse(f"format must be {FORMAT}")
        record = read(EngineReleaseRecord, found)
    except JsonError as error:
        raise EngineReleaseError(str(error)) from None
    if record.cycle != cycle:
        _refuse(f"cycle must be {cycle}, the number of its folder")
    if record.matches < 1:
        _refuse("matches must be 1 or more")
    if not 0 <= record.largest_difference <= TOLERANCE:
        _refuse(f"largest_difference must be from 0 to {TOLERANCE}")
    return record


def _refuse(problem: str) -> NoReturn:
    raise EngineReleaseError(problem)


def check_can_follow(release: Release, scored: ScoredCycle, current: Release) -> None:
    """Raise EngineReleaseError unless the release can still ship on this cycle's evidence.

    current is the release that main has.
    """
    record = scored.record
    if record.outcome != "evidence":
        _refuse(
            f"the outcome of cycle {record.cycle} is {record.outcome}. Only a candidate whose "
            "outcome is evidence can ship by an engine-release pull request"
        )
    if not same_release(record.locked_release, current):
        _refuse(
            f"the locked release of cycle {record.cycle} is no longer the current release. Test "
            "the new release as the candidate of a later cycle"
        )
    if same_release(release, record.locked_release):
        _refuse("the release is the one that the candidate was tested against")
    if not is_final(release.engine_version):
        _refuse("the release does not have a final version number, so it is not a published one")
