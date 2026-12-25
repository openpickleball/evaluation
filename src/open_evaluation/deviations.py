# SPDX-License-Identifier: AGPL-3.0-or-later
"""The reported deviations of METHOD.md section 14, and the other runs of a cycle.

They depart from the schedule or touch the data. The result stands with every one of them.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from .cycle_plan import StandardReason
from .lock_correction import FirstScore
from .lock_record import LockRecord
from .notes import Note, late_export_reason, missed_expiry_reason, monday_reason
from .records import Rule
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
    """How the matches of an earlier cycle's window changed since an earlier export.

    has_result says whether that cycle has a locked result on origin. since is the cycle that
    was scored on that export, and None means the previous one. instead_of is the cycle whose
    export should have been compared, when it is gone or unreadable and a later one stands for
    it.
    """

    cycle: int
    no_longer_counted: int
    newly_counted: int
    has_result: bool = True
    since: int | None = None
    instead_of: int | None = None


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
class Ended:
    """That a locked run failed with an error of this kind.

    With None, it had no report and no recorded error when this run started.
    """

    error: str | None


@dataclass(frozen=True)
class OtherRun:
    """Another run of this cycle in the private log. The reason is text from outside.

    ended is None for a locked run with a report and no recorded error, and for every
    other kind of run.
    """

    number: int
    started_at: datetime
    kind: RunKind
    reason: str | None
    ended: Ended | None = None


@dataclass(frozen=True)
class ReportedCorrection:
    """A correction of the lock record of this cycle or of an earlier one.

    changed are the names of the values that it changed. reason is None when a rule or a
    code that came later forbids its text, which its public file still has.
    """

    cycle: int
    number: int
    corrected_at: datetime
    changed: tuple[str, ...]
    first_score: FirstScore
    reason: str | None


@dataclass(frozen=True)
class EndedBefore:
    """An earlier cycle, or for a deviation this one, that was declared ended without a result.

    reason is None when a rule or a code that came later forbids its text, which its public
    file still has.
    """

    cycle: int
    reason: str | None


@dataclass(frozen=True)
class UnpublishedDeviation:
    """A deviation of an earlier cycle in the private log that made a report main does not have.

    number is that of the deviation, and run that of its run in the log.
    """

    cycle: int
    number: int | None
    run: int
    started_at: datetime


@dataclass(frozen=True)
class MondayReason:
    """The recorded reason of these missed Mondays."""

    dates: tuple[date, ...]
    text: str


@dataclass(frozen=True)
class Reasons:
    """The recorded reasons of the deviations that no other record explains."""

    missed_mondays: tuple[MondayReason, ...] = ()
    late_export: str | None = None
    missed_expiry: str | None = None


@dataclass(frozen=True)
class Deviations:
    """Every deviation that the records and the data can show.

    overdue_window_matches belongs to the missed expiry days. previous_window is None
    when there was no earlier window to compare. older_windows are those before it, in
    order, without windows_not_compared, the cycles of those for which no export is there.
    previous_unreadable says that the previous cycle's export is there and this version
    cannot read it, and windows_left_out are the cycles of older windows whose days no lock
    record gives.
    The two history numbers are None once the history of the lock was deleted, and
    history_deleted is the rule that had it deleted.

    corrections are those of this cycle's lock and of every earlier one, in order.
    unread_corrections are the tags on origin of those that this run could not use, and
    untagged_corrections the earlier cycles of which only the private records have one.
    These have no tag here, because nobody could find it. reasons are only of deviations
    that are here too. ended_before are the cycles up to this one that were declared ended, in
    order. made_later are the earlier cycles whose exports were all made after this one, so that
    nothing is compared with them.
    """

    missed_mondays: tuple[date, ...]
    late_lock: LateLock | None
    standard_plan_reason: StandardReason | None
    rows_after_lock_date: int
    late_export: LateExport | None
    missed_expiry_days: tuple[date, ...]
    overdue_window_matches: int
    history_added: int | None
    history_removed: int | None
    previous_window: PreviousWindow | None
    other_runs: tuple[OtherRun, ...]
    older_windows: tuple[PreviousWindow, ...] = ()
    previous_unreadable: bool = False
    windows_left_out: tuple[int, ...] = ()
    windows_not_compared: tuple[int, ...] = ()
    corrections: tuple[ReportedCorrection, ...] = ()
    unread_corrections: tuple[str, ...] = ()
    untagged_corrections: tuple[int, ...] = ()
    reasons: Reasons = Reasons()
    history_deleted: Rule | None = None
    ended_before: tuple[EndedBefore, ...] = ()
    made_later: tuple[int, ...] = ()
    unpublished: tuple[UnpublishedDeviation, ...] = ()

    @property
    def unexplained_mondays(self) -> tuple[date, ...]:
        """The missed Mondays without a recorded reason."""
        explained = {day for one in self.reasons.missed_mondays for day in one.dates}
        return tuple(day for day in self.missed_mondays if day not in explained)


def find_deviations(
    *,
    lock: LockRecord,
    counts: WindowCounts,
    export_due: datetime,
    missed_mondays: Sequence[date],
    history_added: int | None,
    history_removed: int | None,
    previous_window: PreviousWindow | None,
    other_runs: Sequence[OtherRun],
    older_windows: Sequence[PreviousWindow] = (),
    previous_unreadable: bool = False,
    windows_left_out: Sequence[int] = (),
    windows_not_compared: Sequence[int] = (),
    corrections: Sequence[ReportedCorrection] = (),
    unread_corrections: Sequence[str] = (),
    untagged_corrections: Sequence[int] = (),
    notes: Sequence[Note] = (),
    history_deleted: Rule | None = None,
    ended_before: Sequence[EndedBefore] = (),
    made_later: Sequence[int] = (),
    unpublished: Iterable[UnpublishedDeviation] = (),
) -> Deviations:
    """The deviations that the lock and the export's counts show, with those given."""
    exported = counts.exported_at
    late_export = exported.replace(second=0, microsecond=0) > export_due
    missed_expiry = tuple(missed_expiry_days(counts))
    return Deviations(
        missed_mondays=tuple(missed_mondays),
        late_lock=_late_lock(lock),
        standard_plan_reason=lock.standard_plan_reason,
        rows_after_lock_date=lock.rows_after_lock_date,
        late_export=LateExport(export_due, exported) if late_export else None,
        missed_expiry_days=missed_expiry,
        overdue_window_matches=counts.overdue_window_matches,
        history_added=history_added,
        history_removed=history_removed,
        previous_window=previous_window,
        other_runs=tuple(other_runs),
        older_windows=tuple(older_windows),
        previous_unreadable=previous_unreadable,
        windows_left_out=tuple(windows_left_out),
        windows_not_compared=tuple(windows_not_compared),
        corrections=tuple(corrections),
        unread_corrections=tuple(unread_corrections),
        untagged_corrections=tuple(untagged_corrections),
        # A note can be on something that did not happen, and the report says nothing of that.
        reasons=Reasons(
            missed_mondays=_monday_reasons(notes, missed_mondays),
            late_export=late_export_reason(notes) if late_export else None,
            missed_expiry=missed_expiry_reason(notes) if missed_expiry else None,
        ),
        history_deleted=history_deleted,
        ended_before=tuple(ended_before),
        made_later=tuple(made_later),
        unpublished=tuple(unpublished),
    )


def _monday_reasons(notes: Sequence[Note], days: Sequence[date]) -> tuple[MondayReason, ...]:
    """The reasons of these Mondays. Those with the same text are put together."""
    found: dict[str, list[date]] = {}
    for day in days:
        text = monday_reason(notes, day)
        if text is not None:
            found.setdefault(text, []).append(day)
    return tuple(MondayReason(tuple(together), text) for text, together in found.items())


def _late_lock(lock: LockRecord) -> LateLock | None:
    if lock.previous is None or lock.previous.set_on == lock.lock_date:
        return None
    return LateLock(lock.previous.set_on, lock.lock_date, lock.late_reason)
