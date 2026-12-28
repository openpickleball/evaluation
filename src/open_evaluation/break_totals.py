# SPDX-License-Identifier: AGPL-3.0-or-later
"""The errors by longest break over all cycles, as running totals (METHOD.md, section 11).

The locked run of a cycle leaves a private record of its table. The totals are worked out again
from the records of all cycles for every report, so nothing depends on an earlier total.

The reports of two cycles have no match in common. But a batch that joins a total can be of
several cycles, and a reader has the rows of all of them. So each batch is searched against
every published sum of every cycle so far, and against every batch before it. One search covers
both numbers, as breaks.py says. few_batches.py has the search.
"""

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from . import OpenEvalError
from .breaks import GROUPS, Breaks
from .cycle_data import MIN_MATCHES, CycleData
from .few_batches import Batch, leaves_a_few
from .few_sums import Factors
from .release import Release
from .rows import engine_values
from .score_record import ScoreRecord
from .typed_json import JsonError, decode

BREAKS_FILE = "break-totals.json"
FORMAT = 1


class BreakRecordError(OpenEvalError):
    """The private record of a cycle's table is damaged, or is not of its public result."""


@dataclass(frozen=True)
class GroupSums:
    """A group of one cycle. shown says whether the cycle's report has its two means."""

    name: str
    matches: int
    shown: bool
    share_mae_sum: float
    brier_sum: float


@dataclass(frozen=True)
class Cell:
    """So many scored matches of a group that no published sum of the report tells apart.

    factors are theirs in each of these sums. A sum has no name, and a cell no code and no date.
    """

    group: str
    size: int
    factors: tuple[int, ...]


@dataclass(frozen=True)
class BreakRecord:
    """The private record of a cycle's table.

    The release is the one that the cycle locked. The fields can never change once a cycle has
    locked, because the code of every later cycle reads them.
    """

    format: int
    cycle: int
    engine_version: str
    parameter_set: str
    groups: tuple[GroupSums, ...]
    cells: tuple[Cell, ...]


@dataclass(frozen=True)
class GroupTotal:
    """A group over all cycles. The means are of the matches in the total, or None without any."""

    name: str
    matches: int
    waiting: int
    share_mae: float | None
    brier: float | None


@dataclass(frozen=True)
class CycleRelease:
    """The release that a cycle locked, which predicted its matches."""

    cycle: int
    engine_version: str
    parameter_set: str


@dataclass(frozen=True)
class BreakTotals:
    """The totals through a cycle. Without the record of one of the cycles there is no group.

    cycles are those that count, and unread those of which the record is missing or damaged.
    """

    groups: tuple[GroupTotal, ...]
    cycles: tuple[CycleRelease, ...]
    unread: tuple[int, ...] = ()


def record_of(data: CycleData, found: Breaks, cycle: int, release: Release) -> BreakRecord:
    """The record of a locked run. found are the groups of its report."""
    # Two sums over the same matches say the same.
    rows = {frozenset(row.items()): row for row in found.rows}.values()
    groups, cells = [], []
    for name, matches in found.groups.items():
        values = engine_values(matches, data.locked)
        groups.append(
            GroupSums(
                name=name,
                matches=len(matches),
                shown=name in found.shown,
                share_mae_sum=math.fsum(values["share_mae"]),
                brier_sum=math.fsum(values["brier"]),
            )
        )
        alike = Counter(tuple(row.get(match.match_id, 0) for row in rows) for match in matches)
        # In the order of the factors, which says nothing of the order of play.
        cells += [Cell(name, size, factors) for factors, size in sorted(alike.items())]
    return BreakRecord(
        format=FORMAT,
        cycle=cycle,
        engine_version=release.engine_version,
        parameter_set=release.parameter_set,
        groups=tuple(groups),
        cells=tuple(cells),
    )


# The reading of a record.


def parse_record(data: bytes, public: ScoreRecord) -> BreakRecord:
    """The record in these bytes. Raises BreakRecordError unless it fits the public result.

    The report names the release, so what a damaged file has in its place never gets there.
    """
    try:
        record = decode(BreakRecord, data)
    except JsonError as error:
        raise BreakRecordError(str(error)) from None
    if record.format != FORMAT:
        raise BreakRecordError(f"the format is {record.format}")
    if record.cycle != public.cycle:
        raise BreakRecordError(f"the record is of cycle {record.cycle}")
    release = public.locked_release
    if (record.engine_version, record.parameter_set) != (
        release.engine_version,
        release.parameter_set,
    ):
        raise BreakRecordError("the release is not the one of the public result")
    _check_counts(record, public.scored_matches)
    return record


def _check_counts(record: BreakRecord, scored: int) -> None:
    """Refuse groups and cells that do not add up, or that no table could have."""
    if tuple(one.name for one in record.groups) != GROUPS:
        raise BreakRecordError("the groups are not those of the method")
    if len({len(cell.factors) for cell in record.cells}) != 1:
        raise BreakRecordError("the cells are not of the same sums")
    if any(cell.size < 1 for cell in record.cells):
        raise BreakRecordError("a cell has no match")
    if len({(cell.group, cell.factors) for cell in record.cells}) < len(record.cells):
        raise BreakRecordError("two cells of a group are alike")
    sizes: Counter[str] = Counter()
    for cell in record.cells:
        sizes[cell.group] += cell.size
    if sizes != Counter({one.name: one.matches for one in record.groups if one.matches}):
        raise BreakRecordError("the cells do not make up the groups")
    if sizes.total() != scored:
        raise BreakRecordError("the matches are not those of the public result")
    for one in record.groups:
        # An error of a share or of a chance is at least 0 and at most 1.
        if not all(0 <= found <= one.matches for found in (one.share_mae_sum, one.brier_sum)):
            raise BreakRecordError("a sum is not one of so many errors")
        if one.shown and one.matches < MIN_MATCHES:
            raise BreakRecordError("a group is shown that is too small")
        if one.matches >= MIN_MATCHES and one.shown != _is_a_row(record, one.name):
            raise BreakRecordError("the published sums do not have just the groups that are shown")


def _is_a_row(record: BreakRecord, name: str) -> bool:
    """Whether one of the published sums is over just this group."""
    own = tuple(int(cell.group == name) for cell in record.cells)
    return own in zip(*(cell.factors for cell in record.cells), strict=True)


# The totals.


def add_up(records: Iterable[BreakRecord]) -> BreakTotals:
    """The totals through the last of these records, which come in the order of the cycles.

    A group that its report shows joins at once: a reader knows its sum already. The others
    wait. Of these the largest number that waits comes first, and the first of equal ones.
    """
    records = tuple(records)
    sums_of = {(record.cycle, one.name): one for record in records for one in record.groups}
    joined: dict[str, list[GroupSums]] = {name: [] for name in GROUPS}
    waiting: dict[str, dict[int, Factors]] = {name: {} for name in GROUPS}
    rows: dict[int, list[Factors]] = {}
    batches: list[Batch] = []
    for record in records:
        rows[record.cycle], members = _made_up(record)
        hidden = []
        for one in record.groups:
            if one.shown:
                joined[one.name].append(one)
            elif one.matches:
                waiting[one.name][record.cycle] = members[one.name]
                hidden.append(one.name)
        for name in sorted(hidden, key=lambda name: -_size(waiting[name])):
            batch = waiting[name]
            if _size(batch) >= MIN_MATCHES and not leaves_a_few(batch, rows, batches):
                batches.append(batch)
                joined[name] += [sums_of[cycle, name] for cycle in batch]
                waiting[name] = {}
    return BreakTotals(
        groups=tuple(_total(name, joined[name], _size(waiting[name])) for name in GROUPS),
        cycles=tuple(
            CycleRelease(one.cycle, one.engine_version, one.parameter_set) for one in records
        ),
    )


def _made_up(record: BreakRecord) -> tuple[list[Factors], dict[str, Factors]]:
    """The published sums of a cycle's report, and its groups, over made-up codes.

    No two cycles have a code in common.
    """
    rows: list[dict[str, int]] = [{} for _ in record.cells[0].factors]
    groups: defaultdict[str, dict[str, int]] = defaultdict(dict)
    for place, cell in enumerate(record.cells):
        own = [f"{record.cycle}-{place}-{number}" for number in range(cell.size)]
        groups[cell.group].update(dict.fromkeys(own, 1))
        for row, factor in zip(rows, cell.factors, strict=True):
            if factor:
                row.update(dict.fromkeys(own, factor))
    return [*rows], {**groups}


def _size(batch: Batch) -> int:
    return sum(map(len, batch.values()))


def _total(name: str, joined: Sequence[GroupSums], waiting: int) -> GroupTotal:
    matches = sum(one.matches for one in joined)
    if not matches:
        return GroupTotal(name, 0, waiting, None, None)
    # fsum rounds once, so the order in which they joined changes nothing.
    return GroupTotal(
        name=name,
        matches=matches,
        waiting=waiting,
        share_mae=math.fsum(one.share_mae_sum for one in joined) / matches,
        brier=math.fsum(one.brier_sum for one in joined) / matches,
    )
