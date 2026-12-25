# SPDX-License-Identifier: AGPL-3.0-or-later
"""The declarations that a cycle ended without a result (METHOD.md section 14).

One is the file ended.json in the cycle's public folder. A person writes it, and it counts
once it is on origin's main, unless the cycle has its result.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from . import OpenEvalError
from .codes import HAS_CODE_FORM, looks_like_code
from .lock_correction import is_plain_line
from .records import Records
from .run_record import read_run_records
from .score_sources import CycleNames
from .source import files_at
from .typed_json import JsonError, decode

ENDED_FILE = "ended.json"
# With exactly this reason the lock never counted. With any other one the run could not finish.
LOCKED_LATE = "locked late"
_LOCK_TAG = re.compile("refs/tags/cycle-([0-9]{2,})-lock")


class EndedError(OpenEvalError):
    """An ended.json does not hold what it should."""


@dataclass(frozen=True)
class EndedCycle:
    """The content of an ended.json."""

    cycle: int
    reason: str

    @property
    def locked_late(self) -> bool:
        return self.reason == LOCKED_LATE


def ended_file(cycle: int) -> str:
    return f"{CycleNames(cycle).folder}/{ENDED_FILE}"


def parse_ended(data: bytes, cycle: int) -> EndedCycle:
    """The declaration of this cycle. Raises EndedError when it is not valid."""
    try:
        found = decode(EndedCycle, data)
    except JsonError as error:
        raise EndedError(str(error)) from None
    if found.cycle != cycle:
        raise EndedError(f"cycle must be {cycle}, the number of its folder")
    if not is_plain_line(found.reason):
        raise EndedError("reason must be one line of printable ASCII, and not empty")
    if looks_like_code(found.reason):
        raise EndedError(f"reason {HAS_CODE_FORM}")
    # Else a slip of the pen would leave the lock as one that counts.
    words = " ".join(re.findall("[a-z]+", found.reason.lower()))
    if words == LOCKED_LATE and found.reason != LOCKED_LATE:
        raise EndedError(f'for a lock that was late, reason must be exactly "{LOCKED_LATE}"')
    return found


def finished_run(store: Records, cycle: int) -> int | None:
    """The first run on what the lock fixed that made its report, or None without one.

    Somebody can have seen that result, so it has to be published (METHOD.md section 14). An
    error that ended a run while it wrote its files left a failure.txt.
    """
    for number, run in read_run_records(store, cycle).items():
        folder = store.run_folder(cycle, number)
        made = (folder / "report/report.md").exists() and not (folder / "failure.txt").exists()
        if run.kind == "locked" and made:
            return number
    return None


def read_ended(
    top: Path, main: str, refs: Mapping[str, str], store: Records
) -> dict[int, EndedCycle]:
    """The declarations on main that count, by cycle. refs are those of origin.

    main is a commit that is here. A cycle that never locked cannot have ended, and one that
    has its result keeps it. Nor does a declaration count beside a finished run, but for that
    of a lock that was too late: such a lock never had a result.
    """
    locked = [int(found[1]) for found in map(_LOCK_TAG.fullmatch, refs) if found]
    names = {
        ended_file(cycle): cycle for cycle in locked if CycleNames(cycle).score_tag not in refs
    }
    ended = {}
    for name, data in files_at(top, main, *names).items() if names else ():
        try:
            found = parse_ended(data, names[name])
        except EndedError as error:
            raise EndedError(f"{name} on main: {error}") from None
        if found.locked_late or finished_run(store, found.cycle) is None:
            ended[found.cycle] = found
    return dict(sorted(ended.items()))


def late_cycles(ended: Mapping[int, EndedCycle]) -> frozenset[int]:
    """The cycles whose lock was declared too late to count."""
    return frozenset(cycle for cycle, one in ended.items() if one.locked_late)
