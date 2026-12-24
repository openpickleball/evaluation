# SPDX-License-Identifier: AGPL-3.0-or-later
"""The reported deviations of METHOD.md section 14, and the other runs of a cycle.

They depart from the schedule or touch the data. The result stands with every one of them.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from .cycle_plan import StandardReason
from .lock_record import LockRecord
from .window_counts import WindowCounts, missed_expiry_days

RunKind = Literal["submitters", "locked", "deviation", "refused"]
RefusalCause = Literal["missing-parts", "unreadable-export"]


@dataclass(frozen=True)
class LateLock:
    """A lock taken in a later session than the count that ended the previous cycle."""

    stop_set_on: date
    lock_date: date
    reason: str | None


@dataclass(frozen=True)
class LateExport:
    due: datetime
    exported_at: datetime


@dataclass(frozen=True)
class PreviousWindow:
    """How the matches of an earlier cycle's window changed since the previous cycle's export."""

    cycle: int
    no_longer_counted: int
    newly_counted: int


@dataclass(frozen=True)
class FailedAttempt:
    """A run of the locked code that failed, which METHOD.md section 14 wants before a deviation.

    cause is the kind of error that ended it before its report, or for a run that was
    refused at the start its RefusalCause.
    """

    number: int
    started_at: datetime
    data_version: str
    cause: str
    refused: bool


@dataclass(frozen=True)
class OtherRun:
    """Another run of this cycle in the private log. The reason is text from outside."""

    number: int
    started_at: datetime
    kind: RunKind
    reason: str | None


@dataclass(frozen=True)
class Deviations:
    """Every deviation that the records and the data can show.

    overdue_window_matches belongs to the missed expiry days. previous_window is None
    when there was no earlier window to compare. older_windows are those before it, in
    order, and are empty when there is none or none was compared. previous_unreadable says
    that the previous cycle's export is there and this version cannot read it, and
    windows_left_out are the cycles of older windows whose days no lock record gives.
    """

    missed_mondays: tuple[date, ...]
    late_lock: LateLock | None
    standard_plan_reason: StandardReason | None
    rows_after_lock_date: int
    late_export: LateExport | None
    missed_expiry_days: tuple[date, ...]
    overdue_window_matches: int
    history_added: int
    history_removed: int
    previous_window: PreviousWindow | None
    other_runs: tuple[OtherRun, ...]
    older_windows: tuple[PreviousWindow, ...] = ()
    previous_unreadable: bool = False
    windows_left_out: tuple[int, ...] = ()


def find_deviations(
    *,
    lock: LockRecord,
    counts: WindowCounts,
    export_due: datetime,
    missed_mondays: Sequence[date],
    history_added: int,
    history_removed: int,
    previous_window: PreviousWindow | None,
    other_runs: Sequence[OtherRun],
    older_windows: Sequence[PreviousWindow] = (),
    previous_unreadable: bool = False,
    windows_left_out: Sequence[int] = (),
) -> Deviations:
    """The deviations that the lock and the export's counts show, with those given."""
    exported = counts.exported_at
    late_export = exported.replace(second=0, microsecond=0) > export_due
    return Deviations(
        missed_mondays=tuple(missed_mondays),
        late_lock=_late_lock(lock),
        standard_plan_reason=lock.standard_plan_reason,
        rows_after_lock_date=lock.rows_after_lock_date,
        late_export=LateExport(export_due, exported) if late_export else None,
        missed_expiry_days=tuple(missed_expiry_days(counts)),
        overdue_window_matches=counts.overdue_window_matches,
        history_added=history_added,
        history_removed=history_removed,
        previous_window=previous_window,
        other_runs=tuple(other_runs),
        older_windows=tuple(older_windows),
        previous_unreadable=previous_unreadable,
        windows_left_out=tuple(windows_left_out),
    )


def _late_lock(lock: LockRecord) -> LateLock | None:
    if lock.previous is None or lock.previous.set_on == lock.lock_date:
        return None
    return LateLock(lock.previous.set_on, lock.lock_date, lock.late_reason)
