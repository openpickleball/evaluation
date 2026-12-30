# SPDX-License-Identifier: AGPL-3.0-or-later
"""Everything that the report of one score run says, before it is put into words."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

from .break_totals import BreakTotals
from .candidate_sections import Section
from .criteria import Decision
from .cycle_data import CycleData
from .deviations import Deviations, FailedAttempt
from .gap_comparison import GapComparison, GapSeries
from .group_results import GroupResult
from .information import Information
from .lock_record import LockRecord
from .monitoring_report import Monitoring
from .play_checks import PlayChecks
from .published_sets import Compared
from .release import Release
from .rows import Comparison, Table
from .window import Stop
from .window_counts import WindowCounts

SubmitterCheck = Literal["found", "nothing-found"]


@dataclass(frozen=True)
class ShownLabelChange:
    """A release that changed only a label, as the report can show it.

    number is that of its record, which has the release and the one that it replaced. reason is
    None when a rule or a code that came later forbids its text, which the record still has.
    before_previous says that it came before the previous lock.
    """

    number: int
    release: Release
    replaces: Release
    reason: str | None
    before_previous: bool = False


@dataclass(frozen=True)
class CycleResult:
    """One score run of a cycle.

    differences says in words what differs from the lock. It is empty for a locked run, and for
    a deviation that only runs the score again. locked_result_exists is for a deviation. changes
    are the short ids of the commits between the two locks that touched the method or the code,
    and label_changes the releases that changed only a label and that no public report of an
    earlier cycle has named. release is what the run scored, which is the locked release unless
    a deviation changed it. previous_lock is the last correction, or the original record when
    this machine cannot use the corrections. previous_corrected then has their tags, and is
    empty otherwise. compared is how the matches behind the results compare with those of the
    cycle's other reports. failed_attempt is why there can be a deviation before any locked
    result. monitoring is what the public may know of the monitoring of the open window, and
    ended_monitoring the same of each earlier cycle that ended without a result and has no
    public report, or None when its records cannot be read.

    A cycle without a result (CycleData.no_result) has no table, comparison, section or
    information. A
    comparison whose numbers are withheld is the one that its shown() gives. break_totals are the
    running totals by longest break, or None in a locked run when an error kept them from being
    worked out. A deviation never has them. like_v1 are the parameter sets with the rating settings
    of v1: itself, and those that differ from it by label changes only. like_v2 are the same for v2.
    groups are the results of singles and of rally matches, which are not there either in a cycle
    without a result. gap is the comparison with the players' own estimates, or why there is none.
    gap_series says which official reports in a row reopen its decision. A deviation never has it.
    """

    kind: Literal["locked", "deviation"]
    deviation_number: int | None
    deviation_reason: str | None
    differences: tuple[str, ...]
    locked_result_exists: bool
    lock: LockRecord
    previous_lock: LockRecord | None
    changes: tuple[str, ...]
    release: Release
    data: CycleData
    table: Table | None
    comparison: Comparison | None
    decision: Decision | None
    sections: tuple[Section, ...]
    missing: tuple[str, ...]
    information: Information | None
    checks: PlayChecks
    submitter_check: SubmitterCheck
    stopped: Stop
    export_due: datetime
    deviations: Deviations
    run_date: date
    previous_corrected: tuple[str, ...] = ()
    compared: Compared = Compared()
    failed_attempt: FailedAttempt | None = None
    monitoring: Monitoring = Monitoring()
    ended_monitoring: Mapping[int, Monitoring | None] = field(default_factory=dict)
    break_totals: BreakTotals | None = None
    label_changes: tuple[ShownLabelChange, ...] = ()
    like_v1: frozenset[str] = frozenset({"v1"})
    like_v2: frozenset[str] = frozenset({"v2"})
    groups: tuple[GroupResult, ...] = ()
    gap: GapComparison = GapComparison(why_none="no_file")
    gap_series: GapSeries | None = None

    def __post_init__(self) -> None:
        has_candidate = self.data.plan.candidate is not None
        if self.data.no_result is not None:
            groups = [one.table for one in self.groups if one.table is not None]
            results = (
                *(self.table, self.comparison, self.sections, self.information, groups),
                self.gap.reading,
            )
            if any(results) or self.break_totals is not None:
                raise ValueError("too few matches or nearly all calls even gives no results")
            if self.decision is not None and self.decision.criteria:
                raise ValueError("too few matches or nearly all calls even gives no criterion")
        elif self.table is None or self.information is None:
            raise ValueError("a cycle with a result needs its numbers")
        elif (self.comparison is not None) != has_candidate:
            raise ValueError("a comparison belongs to a cycle with a candidate, and to no other")
        if self.comparison is not None and self.comparison != self.comparison.shown():
            raise ValueError("a report cannot hold the numbers that it withholds")
        if self.kind == "deviation":
            if self.deviation_number is None or self.deviation_reason is None:
                raise ValueError("a deviation needs its number and its reason")
            if self.break_totals is not None:
                raise ValueError("only the locked run of a cycle has the running totals")
            if self.gap_series is not None:
                raise ValueError("only the locked run of a cycle has the reports in a row")
        elif self.differences:
            raise ValueError("nothing differs from the lock in a locked run")
        elif has_candidate and (
            self.decision is None or bool(self.decision.criteria) == self.data.untested
        ):
            raise ValueError("the locked run of a cycle with a candidate needs its decision")

    @property
    def counts(self) -> WindowCounts:
        return self.checks.counts

    @property
    def is_deviation(self) -> bool:
        return self.kind == "deviation"

    @property
    def run_name(self) -> str:
        """What the CSV files and the figures call this run."""
        return f"deviation {self.deviation_number}" if self.is_deviation else "locked"
