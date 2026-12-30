# SPDX-License-Identifier: AGPL-3.0-or-later
"""The errors by longest break over all cycles, as running totals (METHOD.md, section 11).

The locked run of a cycle leaves a private record of its table, and of the waiting matches that
joined a total in its report. A later report never decides again what has joined. So a published
total stays in every later one, in whatever order the cycles are scored and whatever the code of
the day would join.

The reports of two cycles have no match in common. But a batch that joins a total can be of
several cycles, and a reader has the rows of all of them. So each new batch is searched against
every published sum of every cycle, and against every batch before it. One search covers both
numbers, as breaks.py says. few_batches.py has the search.
"""

import hashlib
import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from . import OpenEvalError
from .breaks import GROUPS, Breaks
from .cycle_data import MIN_MATCHES, CycleData
from .few_batches import Batch, leaves_a_few
from .few_sums import Factors
from .release import Release
from .rows import engine_values
from .score_record import ScoreRecord
from .typed_json import JsonError, decode, encode

BREAKS_FILE = "break-totals.json"
FORMAT = 1
# A cycle with so many scored matches has a record, unless the locked release called nearly all of
# them even. A group or a batch in a record has as many. The number never changes, also when
# MIN_MATCHES does, because the records of old cycles go by it.
LEAST_IN_A_RECORD = 20
_LARGEST_FACTOR = 2_147_483_646  # the search counts modulo the next number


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
class JoinedBatch:
    """The waiting matches of a group that joined its total together, by their cycles."""

    group: str
    cycles: tuple[int, ...]


@dataclass(frozen=True)
class BreakRecord:
    """The private record of a cycle's table, and of what joined a total in its report.

    The release is the one that the cycle locked, and run the number of the locked run. sha256 is
    that of the file with an empty text in its place. The fields can never change once a cycle
    has locked, because the code of every other cycle reads them.
    """

    format: int
    cycle: int
    run: int
    engine_version: str
    parameter_set: str
    groups: tuple[GroupSums, ...]
    cells: tuple[Cell, ...]
    batches: tuple[JoinedBatch, ...]
    sha256: str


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
    """The totals of a report, or the reasons why it has none.

    cycles are those that count, and batches what joins in this report. Without totals all of them
    are empty, and the others name cycles: unread those whose record is missing or damaged,
    disagreeing those whose records say something of a batch that cannot be, and unpublished those
    with a finished run whose result is not public.
    """

    groups: tuple[GroupTotal, ...] = ()
    cycles: tuple[CycleRelease, ...] = ()
    batches: tuple[JoinedBatch, ...] = ()
    unread: tuple[int, ...] = ()
    disagreeing: tuple[int, ...] = ()
    unpublished: tuple[int, ...] = ()


def record_of(data: CycleData, found: Breaks, cycle: int, release: Release) -> BreakRecord:
    """What sealed() makes the record of a locked run from. found are the groups of its report."""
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
        run=0,
        engine_version=release.engine_version,
        parameter_set=release.parameter_set,
        groups=tuple(groups),
        cells=tuple(cells),
        batches=(),
        sha256="",
    )


def sealed(record: BreakRecord, run: int, batches: Sequence[JoinedBatch]) -> BreakRecord:
    """The record as the run keeps it. Raises BreakRecordError when no report could read it."""
    found = replace(record, run=run, batches=tuple(batches))
    found = replace(found, sha256=_digest(found))
    _check(found)
    return found


def _digest(record: BreakRecord) -> str:
    return hashlib.sha256(encode(replace(record, sha256=""))).hexdigest()


# The reading of a record.


def parse_record(data: bytes, public: ScoreRecord, run: int) -> BreakRecord:
    """The record in these bytes. Raises BreakRecordError unless it is that of the public run.

    The report names the release, so what a damaged file has in its place never gets there.
    """
    try:
        record = decode(BreakRecord, data)
    except JsonError as error:
        raise BreakRecordError(str(error)) from None
    if record.format != FORMAT:
        raise BreakRecordError(f"the format is {record.format}")
    if (record.cycle, record.run) != (public.cycle, run):
        raise BreakRecordError(f"the record is of run {record.run} of cycle {record.cycle}")
    release = public.locked_release
    if (record.engine_version, record.parameter_set) != (
        release.engine_version,
        release.parameter_set,
    ):
        raise BreakRecordError("the release is not the one of the public result")
    if record.sha256 != _digest(record):
        raise BreakRecordError("the content is not the one that the run wrote")
    _check(record)
    if sum(one.matches for one in record.groups) != public.scored_matches:
        raise BreakRecordError("the matches are not those of the public result")
    return record


def _check(record: BreakRecord) -> None:
    """Refuse a record that does not agree with itself, or that no table could have."""
    _check_groups(record)
    _check_batches(record)


def _check_groups(record: BreakRecord) -> None:
    if tuple(one.name for one in record.groups) != GROUPS:
        raise BreakRecordError("the groups are not those of the method")
    if len({len(cell.factors) for cell in record.cells}) != 1:
        raise BreakRecordError("the cells are not of the same sums")
    if any(cell.size < 1 for cell in record.cells):
        raise BreakRecordError("a cell has no match")
    if not all(0 <= one <= _LARGEST_FACTOR for cell in record.cells for one in cell.factors):
        raise BreakRecordError("a factor is out of range")
    if len({(cell.group, cell.factors) for cell in record.cells}) < len(record.cells):
        raise BreakRecordError("two cells of a group are alike")
    sizes: Counter[str] = Counter()
    for cell in record.cells:
        sizes[cell.group] += cell.size
    if sizes != Counter({one.name: one.matches for one in record.groups if one.matches}):
        raise BreakRecordError("the cells do not make up the groups")
    for one in record.groups:
        # An error of a share or of a chance is at least 0 and at most 1.
        if not all(0 <= found <= one.matches for found in (one.share_mae_sum, one.brier_sum)):
            raise BreakRecordError("a sum is not one of so many errors")
        if one.shown and one.matches < LEAST_IN_A_RECORD:
            raise BreakRecordError("a group is shown that is too small")
        if one.matches >= LEAST_IN_A_RECORD and one.shown != _is_a_row(record, one.name):
            raise BreakRecordError("the published sums do not have just the groups that are shown")


def _is_a_row(record: BreakRecord, name: str) -> bool:
    """Whether one of the published sums is over just this group."""
    own = tuple(int(cell.group == name) for cell in record.cells)
    return own in zip(*(cell.factors for cell in record.cells), strict=True)


def _check_batches(record: BreakRecord) -> None:
    names = [batch.group for batch in record.batches]
    if not set(names) <= set(GROUPS) or len(set(names)) < len(names):
        raise BreakRecordError("the groups of the batches are not some of those of the method")
    for batch in record.batches:
        if not batch.cycles or batch.cycles != tuple(sorted(set(batch.cycles))):
            raise BreakRecordError("the cycles of a batch are not in order")


# The totals.


def add_up(published: Sequence[BreakRecord], own: BreakRecord) -> BreakTotals:
    """The totals of a report, from the records of all other cycles with a result and its own.

    In the total are every group that its cycle's report shows, because a reader knows its sum,
    and every batch that joined in another report. All others wait. Then the group with the most
    that wait comes first, and the first of equal ones. The order of the results never matters.
    """
    records = {one.cycle: one for one in sorted((*published, own), key=lambda one: one.cycle)}
    if found := _disagreeing(published):
        return BreakTotals(disagreeing=found)
    rows: dict[int, list[Factors]] = {}
    members: dict[int, dict[str, Factors]] = {}
    for cycle, record in records.items():
        rows[cycle], members[cycle] = _made_up(record)
    stored = [batch for record in published for batch in record.batches]
    batches: list[Batch] = [
        {cycle: members[cycle][one.group] for cycle in one.cycles} for one in stored
    ]
    has_joined = {(one.group, cycle) for one in stored for cycle in one.cycles}
    waiting: dict[str, dict[int, Factors]] = {name: {} for name in GROUPS}
    for cycle, record in records.items():
        for one in record.groups:
            if one.matches and not one.shown and (one.name, cycle) not in has_joined:
                waiting[one.name][cycle] = members[cycle][one.name]
    new = []
    for name in _most_first(waiting):
        batch = waiting[name]
        if _size(batch) >= MIN_MATCHES and not leaves_a_few(batch, rows, batches):
            batches.append(batch)
            new.append(JoinedBatch(name, tuple(batch)))
            waiting[name] = {}
    return BreakTotals(
        groups=tuple(
            _total(
                name,
                [
                    one
                    for cycle, record in records.items()
                    for one in record.groups
                    if one.name == name and cycle not in waiting[name]
                ],
                _size(waiting[name]),
            )
            for name in GROUPS
        ),
        cycles=tuple(
            CycleRelease(cycle, one.engine_version, one.parameter_set)
            for cycle, one in records.items()
        ),
        batches=tuple(new),
    )


def _most_first(waiting: Mapping[str, Batch]) -> list[str]:
    return sorted(waiting, key=lambda name: -_size(waiting[name]))


def _disagreeing(published: Sequence[BreakRecord]) -> tuple[int, ...]:
    """The cycles whose records have a batch that cannot be, beside what the others say.

    A batch has at least 20 matches of groups that waited, each in one batch only. It can only
    name a cycle that was public then. So one that names the cycle of this report is wrong too.
    """
    groups = {
        (one.name, record.cycle): one
        for record in published
        for one in record.groups
        if one.matches and not one.shown
    }
    found: set[int] = set()
    first: dict[tuple[str, int], int] = {}
    for record in published:
        for batch in record.batches:
            places = [(batch.group, cycle) for cycle in batch.cycles]
            sizes = [groups[place].matches for place in places if place in groups]
            if len(sizes) < len(places) or sum(sizes) < LEAST_IN_A_RECORD:
                found.add(record.cycle)
            for place in places:
                if first.setdefault(place, record.cycle) != record.cycle:
                    found |= {first[place], record.cycle}
    return tuple(sorted(found))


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
