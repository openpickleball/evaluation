# SPDX-License-Identifier: AGPL-3.0-or-later
"""The deviations and alarms of a report that need a note, and the command that records it."""

import shlex
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .deviations import Deviations
from .monitoring_report import Monitoring
from .notes import About


@dataclass(frozen=True)
class NoteSubject:
    """What a note is about, as the options of open-eval note give it.

    cycle is an earlier one that the note belongs to, and None is the cycle of the report.
    """

    about: About
    dates: tuple[date, ...] = ()
    checkpoint: int | None = None
    cycle: int | None = None

    @property
    def words(self) -> str:
        match self.about:
            case "missed-monday":
                noun = "Monday" if len(self.dates) == 1 else "Mondays"
                return f"the missed {noun} {', '.join(map(str, self.dates))}"
            case "late-export":
                return "the late export"
            case "missed-expiry":
                return "the missed runs of the daily expiry job"
            case "alarm":
                words = f"the alarm of checkpoint {self.checkpoint}"
                return words if self.cycle is None else f"{words} of cycle {self.cycle}"

    def command(self, repo: Path, records: Path, cycle: int) -> str:
        """The command that records a note on this, with TEXT where its words go."""
        words = ["open-eval", "note", "--records", str(records), "--repo", str(repo)]
        own = cycle if self.cycle is None else self.cycle
        words += ["--cycle", str(own), "--about", self.about]
        for day in self.dates:
            words += ["--date", str(day)]
        if self.checkpoint is not None:
            words += ["--checkpoint", str(self.checkpoint)]
        return shlex.join([*words, "--text", "TEXT"])


def note_subjects(
    deviations: Deviations, monitoring: Monitoring
) -> Iterator[tuple[NoteSubject, str | None]]:
    """All that a report needs a note for, with the text in force or None.

    Mondays with one text come together, and each one without a text comes alone, because
    each can have a reason of its own.
    """
    reasons = deviations.reasons
    for one in reasons.missed_mondays:
        yield NoteSubject("missed-monday", one.dates), one.text
    for day in deviations.unexplained_mondays:
        yield NoteSubject("missed-monday", (day,)), None
    if deviations.late_export is not None:
        yield NoteSubject("late-export"), reasons.late_export
    if deviations.missed_expiry_days:
        yield NoteSubject("missed-expiry"), reasons.missed_expiry
    for look in monitoring.looks:
        if look.alarm:
            yield NoteSubject("alarm", checkpoint=look.checkpoint), look.finding
