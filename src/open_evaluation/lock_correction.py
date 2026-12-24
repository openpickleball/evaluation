# SPDX-License-Identifier: AGPL-3.0-or-later
"""The correction of a lock record that was wrong from the start (METHOD.md section 14).

A correction says again what the lock fixed. It can change only the values that have to
match the files and engines of the lock, and never what was tested, the dates or the
history. The original record stays, and lock-r1.md stands beside lock.md.
"""

import re
from dataclasses import dataclass, fields
from datetime import datetime, timedelta
from typing import Literal

from .cycle_plan import cycle_label
from .lock_record import EngineLock, LockRecord, lock_sections
from .records import Records, RecordsError
from .report_text import bullets, code, document, escape_outside, heading, paragraph, table
from .typed_json import decode

# Every other field of a lock record is fixed for good.
CHANGEABLE = frozenset(
    {
        "commit",
        "rule",
        "standard_plan_reason",
        "method_sha256",
        "plan_sha256",
        "cycle_json_sha256",
        "release_json_sha256",
        "package_sha256",
        "locked_release",
        "candidate",
    }
)
FirstScore = Literal["not_started", "started", "public"]
# A started run without a result can be repeated, so only a public one says that it stands.
_ORDER = {
    "not_started": "It was made before any locked score run of the cycle started.",
    "started": (
        "It was made after a locked score run of the cycle had started, and before the result of "
        "a locked run was public. It changes nothing that decides a number, and it creates no new "
        "result."
    ),
    "public": (
        "It was made after the locked result of the cycle was public. It creates no new result, "
        "and the published result stands."
    ),
}
_ENGINES = ("locked_release", "candidate")
_CORRECTION_FILE = re.compile(r"lock-r[1-9][0-9]*\.md")
_COMMIT = re.compile("[0-9a-f]{40}|[0-9a-f]{64}")
# Unicode tables change with the version of Python, and with them what escape_outside gives.
# In ASCII, every version makes the same bytes.
_REASON = re.compile("[ -~]+")
# What a cell with code can hold: printable ASCII with no backtick and no pipe.
_CELL = re.compile("[!-_a-z{}~](?:[ -_a-z{}~]*[!-_a-z{}~])?")


class CorrectionError(RecordsError):
    """The record of a correction is not one that a correction can have."""


@dataclass(frozen=True)
class LockCorrection:
    """One correction of a cycle's lock record. lock is the full corrected record.

    corrects is the commit that the tag before this correction names: the lock's for the
    first, and that of the correction before for every later one. first_score says how far
    the first locked score run was: not started, started with no public result, or public.
    The fields can never change once a cycle has locked, because the locked code of other
    cycles reads this record.
    """

    cycle: int
    number: int
    corrects: str
    corrected_at: datetime
    reason: str
    first_score: FirstScore
    lock: LockRecord


@dataclass(frozen=True)
class CorrectedLock:
    """A correction, and the record that was in force before it."""

    correction: LockCorrection
    before: LockRecord

    @property
    def changed(self) -> tuple[str, ...]:
        """The names of the values that it changed."""
        return changed_fields(self.before, self.correction.lock)


def correction_tag(cycle: int, number: int) -> str:
    """The tag of a correction. Number 0 stands for the lock itself."""
    lock = f"cycle-{cycle_label(cycle)}-lock"
    return f"{lock}-r{number}" if number else lock


def correction_file(cycle: int, number: int) -> str:
    """The public file of a correction."""
    return f"cycles/{cycle_label(cycle)}/lock-r{number}.md"


def is_correction_file(name: str) -> bool:
    """Whether a file of a cycle's folder has the name of a correction."""
    return _CORRECTION_FILE.fullmatch(name) is not None


def changed_fields(before: LockRecord, after: LockRecord) -> tuple[str, ...]:
    """The changeable values that differ, in order. Those of an engine have its name in front."""
    then, now = _values(before), _values(after)
    return tuple(name for name in then if then[name] != now[name])


def _values(record: LockRecord) -> dict[str, str | None]:
    """The changeable values by name. An engine that is not there has None for each of its own."""
    values: dict[str, str | None] = {}
    for field in fields(LockRecord):
        if field.name not in CHANGEABLE:
            continue
        value = getattr(record, field.name)
        if field.name in _ENGINES:
            for part in fields(EngineLock):
                values[f"{field.name}.{part.name}"] = getattr(value, part.name, None)
        else:
            values[field.name] = value
    return values


def is_plain_line(text: str) -> bool:
    """Whether this is one line of printable ASCII, and not blank."""
    return bool(text.strip() and _REASON.fullmatch(text))


def check_reason_form(reason: str) -> None:
    """Refuse a reason that another version of Python could write in another way."""
    if not is_plain_line(reason):
        raise CorrectionError(
            "the reason of a correction must be one line of printable ASCII, and not empty"
        )


def check_correction(correction: LockCorrection, original: LockRecord, before: LockRecord) -> None:
    """Raise CorrectionError unless this can correct the record before it.

    render_correction then gives a text for it.
    """
    for field in fields(LockRecord):
        # By their text, because the same moment in another time zone is shown in another way.
        old, new = repr(getattr(original, field.name)), repr(getattr(correction.lock, field.name))
        if field.name not in CHANGEABLE and new != old:
            raise CorrectionError(f"it changes {field.name}, and no correction can change that")
    if not changed_fields(before, correction.lock):
        raise CorrectionError("it changes nothing")
    if not _COMMIT.fullmatch(correction.corrects):
        raise CorrectionError("corrects is not a commit")
    at = correction.corrected_at
    if at.utcoffset() != timedelta(0) or at.microsecond:
        raise CorrectionError("corrected_at is not a time in UTC in whole seconds")
    check_reason_form(correction.reason)
    for record in (before, correction.lock):
        for name, value in _values(record).items():
            if value is not None and not _CELL.fullmatch(value):
                raise CorrectionError(f"{name} holds text that no lock record has")


def parse_correction(
    data: bytes, number: int, original: LockRecord, before: LockRecord
) -> LockCorrection:
    """The correction in these bytes, once it is the one with this number of original's cycle."""
    correction = decode(LockCorrection, data)
    for name, expected in {"cycle": original.cycle, "number": number}.items():
        if getattr(correction, name) != expected:
            raise CorrectionError(f"its {name} is {getattr(correction, name)}, not {expected}")
    check_correction(correction, original, before)
    return correction


def read_lock(store: Records, cycle: int) -> LockRecord:
    """The record that the lock itself made."""
    return decode(LockRecord, store.lock(cycle))


def read_corrections(store: Records, cycle: int) -> tuple[LockCorrection, ...]:
    """Every correction of a cycle's lock record, in order, each one checked.

    This reads the private records only. A score also checks them against origin.
    """
    original = before = read_lock(store, cycle)
    kept = store.corrections(cycle)
    if list(kept) != list(range(1, len(kept) + 1)):
        raise CorrectionError(
            f"the numbers of the corrections of cycle {cycle} in {store.root} have a gap: "
            f"{', '.join(map(str, kept))}"
        )
    found = []
    for number, data in kept.items():
        try:
            correction = parse_correction(data, number, original, before)
        except CorrectionError as error:
            tag = correction_tag(cycle, number)
            raise CorrectionError(f"the record of {tag} in {store.root}: {error}") from None
        found.append(correction)
        before = correction.lock
    return tuple(found)


def lock_in_force(store: Records, cycle: int) -> LockRecord:
    """The lock record of a cycle as its last finished correction left it.

    It reads no origin, so a correction that is public and unfinished here is not in it.
    """
    corrections = read_corrections(store, cycle)
    return corrections[-1].lock if corrections else read_lock(store, cycle)


def unfinished_hint(store: Records, cycle: int) -> str:
    """What to add to a refusal of an engine that is not the one of the lock in force.

    A correction that relock has not finished can be the reason. It is empty without one. A
    relock that was overtaken leaves its record under a number that is finished, for good.
    """
    # In this order, because a relock can finish between the two.
    pending = {number for number, _ in store.pending_corrections(cycle)}
    if not pending - store.corrections(cycle).keys():
        return ""
    return (
        f" A correction of the lock of cycle {cycle} is unfinished on this machine. Run "
        "open-eval relock again to finish it."
    )


def render_correction(correction: LockCorrection, before: LockRecord) -> str:
    """The text of lock-r1.md, with only what lock.md shows too.

    No byte of it can change once a cycle has locked, because the locked code of other
    cycles renders this text again and compares it.
    """
    cycle, number = correction.cycle, correction.number
    then, now = _values(before), _values(correction.lock)
    return document(
        (
            heading(1, f"Correction {number} of the lock of cycle {cycle_label(cycle)}"),
            paragraph(
                "This file corrects the record of what the lock fixed before the window opened "
                f"(`METHOD.md`, section 14). The tag {code(correction_tag(cycle, number))} "
                "identifies the correction. The original record stays as it is, at the tag "
                f"{code(correction_tag(cycle, 0))}."
            ),
            paragraph("Only the record was wrong. The correction changes nothing that was tested."),
            heading(2, "Correction"),
            bullets(
                (
                    f"It corrects: the tag {code(correction_tag(cycle, number - 1))} at commit "
                    f"{code(correction.corrects)}",
                    f"Time: {correction.corrected_at:%Y-%m-%d %H:%M:%S} UTC",
                    f"Reason: {escape_outside(correction.reason)}",
                    _ORDER[correction.first_score],
                )
            ),
            heading(2, "Corrected values"),
            table(
                ("Field", "Before", "After"),
                (
                    (code(name), _cell(then[name]), _cell(now[name]))
                    for name in changed_fields(before, correction.lock)
                ),
            ),
            paragraph("The full corrected record follows."),
            *lock_sections(correction.lock),
        )
    )


def _cell(value: str | None) -> str:
    return "none" if value is None else code(value)
