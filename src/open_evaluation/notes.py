# SPDX-License-Identifier: AGPL-3.0-or-later
"""The private notes of a cycle: the reasons and findings that its report shows.

METHOD.md section 14 has each deviation reported with its reason, and section 12 has each
alarm reported with what the investigation found. note.py writes these records. It is apart
from this file so that the report can read them without an import cycle.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from .lock_correction import is_plain_line
from .monitor_record import CHECKPOINTS
from .records import Records, RecordsError
from .typed_json import JsonError, decode

About = Literal["missed-monday", "late-export", "missed-expiry", "alarm"]
_MONDAY = 0


class NoteRecordError(RecordsError):
    """The notes of a cycle are not ones that note can have written."""


@dataclass(frozen=True)
class Note:
    """One note on a locked cycle.

    dates are the missed Mondays that it explains, and checkpoint is the one whose alarm it
    is about. The fields can never change once a cycle has locked, because its locked code
    reads the notes that newer code wrote.
    """

    cycle: int
    noted_at: datetime
    about: About
    dates: tuple[date, ...]
    checkpoint: int | None
    text: str


def parse_note(data: bytes, cycle: int) -> Note:
    """The note in these bytes, once it is one that note writes on this cycle."""
    try:
        note = decode(Note, data)
    except JsonError as error:
        raise NoteRecordError(str(error)) from None
    if note.cycle != cycle:
        raise NoteRecordError(f"its cycle is {note.cycle}, not {cycle}")
    if note.noted_at.utcoffset() != timedelta(0):
        raise NoteRecordError("noted_at is not in UTC")
    if (note.about == "missed-monday") != bool(note.dates):
        raise NoteRecordError("a note must have dates when it is on missed Mondays, and only then")
    if len(set(note.dates)) != len(note.dates):
        raise NoteRecordError("a date is there twice")
    if any(day.weekday() != _MONDAY for day in note.dates):
        raise NoteRecordError("a date is not a Monday")
    if (note.about == "alarm") != (note.checkpoint is not None):
        raise NoteRecordError("a note must have a checkpoint when it is on an alarm, and only then")
    if note.checkpoint is not None and note.checkpoint not in CHECKPOINTS:
        raise NoteRecordError(f"checkpoint must be one of {', '.join(map(str, CHECKPOINTS))}")
    if not is_plain_line(note.text):
        raise NoteRecordError("text must be one line of printable ASCII, and not empty")
    return note


def read_notes(store: Records, cycle: int) -> tuple[Note, ...]:
    """The notes on a cycle, in order, each one checked.

    Whether the alarm of a checkpoint or a missed Monday exists is not asked here. note
    asks it before it writes.
    """
    kept = store.notes(cycle)
    if list(kept) != list(range(1, len(kept) + 1)):
        raise NoteRecordError(
            f"the numbers of the notes on cycle {cycle} in {store.root} have a gap: "
            f"{', '.join(map(str, kept))}"
        )
    found = []
    for number, data in kept.items():
        try:
            found.append(parse_note(data, cycle))
        except NoteRecordError as error:
            raise NoteRecordError(
                f"note {number} of cycle {cycle} in {store.root}: {error}"
            ) from None
    return tuple(found)


def monday_reason(notes: Sequence[Note], day: date) -> str | None:
    """The recorded reason why a Monday had no count."""
    return _last(note for note in notes if day in note.dates)


def late_export_reason(notes: Sequence[Note]) -> str | None:
    return _last(note for note in notes if note.about == "late-export")


def missed_expiry_reason(notes: Sequence[Note]) -> str | None:
    return _last(note for note in notes if note.about == "missed-expiry")


def alarm_finding(notes: Sequence[Note], checkpoint: int) -> str | None:
    """What the investigation of the alarm of a checkpoint found."""
    return _last(note for note in notes if note.checkpoint == checkpoint)


def _last(notes: Iterable[Note]) -> str | None:
    """The text of the note in force: a later one counts instead of those before it."""
    texts = [note.text for note in notes]
    return texts[-1] if texts else None
