# SPDX-License-Identifier: AGPL-3.0-or-later
"""The export that a cycle is scored on, and what changed in it since earlier ones."""

import hashlib
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import cache, partial

from open_engine import Match

from .count import read_runs
from .dataset import (
    MATCHES_FILE,
    InputError,
    MatchRecord,
    parse_matches,
    parse_rows,
    parse_schedule_cells,
)
from .deviations import PreviousWindow
from .estimates import ESTIMATES_FILE
from .lock_correction import read_lock
from .lock_record import LockRecord
from .play_checks import SUBMITTERS_FILE
from .publish import codes_of_any_file, input_codes
from .records import (
    HISTORY_FILE,
    DeletedExportError,
    Deletion,
    Export,
    MissingExportError,
    Records,
    counts_file,
    estimates_file,
    is_estimates_file,
)
from .run_record import (
    RunRecord,
    first_run,
    first_scoring_run,
    read_run_records,
    runs_to_compare,
)
from .schedule import SCHEDULE_COLUMNS, codes_in
from .score_record import ScoreRecord
from .score_sources import CycleLocks, OlderWindow, ScoreError, previous_cycle
from .typed_json import decode
from .window_counts import (
    COUNTS_FILE,
    UnreadableCountsError,
    WindowCounts,
    WindowCountsError,
    check_disputed,
    parse_counts,
    parse_window_counts,
)

_NO_TIME, _ANY_TIME = (one.replace(tzinfo=UTC) for one in (datetime.min, datetime.max))


@dataclass(frozen=True)
class ScoringExport:
    """An export with its rows read."""

    export: Export
    records: tuple[MatchRecord, ...]

    @property
    def codes(self) -> frozenset[str]:
        return input_codes(self.records)

    def window_ids(self, first: date, last: date) -> set[str]:
        """The matches of any kind that count and were played on these days."""
        return {
            record.match.match_id
            for record in self.records
            if first <= record.match.played_on <= last
        }


@dataclass(frozen=True)
class PublicReport:
    """The public report of an earlier cycle: its result, or else its deviations by number."""

    result: ScoreRecord | None
    deviations: Collection[int] = ()


@dataclass(frozen=True)
class Base:
    """The export that the window of an earlier cycle is compared with, or None and why not.

    since is the cycle that was scored on it. instead_of is the cycle of the export that is gone
    or cannot be read, when this one stands for it. made_later says that every export that could
    be the one was made after the export that is scored, and unreadable that it is there and
    this version cannot read it.
    """

    export: ScoringExport | None
    since: int
    instead_of: int | None = None
    made_later: bool = False
    unreadable: bool = False


@dataclass(frozen=True)
class Earlier:
    """What was read from earlier exports.

    bases are by the cycle of the window, in order, up to the previous cycle.
    codes are those of the scored cycle's own exports and of the ones that are compared with.
    history is None once it was deleted with its export, and history_deleted is then that
    deletion.
    """

    history: tuple[Match, ...] | None
    bases: Mapping[int, Base]
    codes: frozenset[str]
    history_deleted: Deletion | None = None

    @property
    def previous(self) -> Base | None:
        """That of the previous cycle's window."""
        return next(reversed(self.bases.values()), None)

    @property
    def scored(self) -> ScoringExport | None:
        return None if self.previous is None else self.previous.export


def parse_export(export: Export) -> ScoringExport:
    return ScoringExport(export, tuple(parse_matches(export.matches)))


def read_export_for(
    export: Export, locks: CycleLocks, now: datetime
) -> tuple[ScoringExport, WindowCounts]:
    """The rows and the counts, once the export is one that this cycle can be scored on now.

    The counts come first. They name the matches, so a file that was mixed up or
    exported at a wrong time is told from one that this version cannot read.
    """
    try:
        counts = parse_window_counts(
            export.counts or b"", export, locks.lock.window_start, locks.stopped.played_on
        )
    except UnreadableCountsError as error:
        if error.exported_at is not None and error.exported_at.utcoffset() is not None:
            _check_time(error.exported_at, locks, now)
        raise
    _check_time(counts.exported_at, locks, now)
    found = parse_export(export)
    check_disputed(counts)
    return found, counts


def _check_time(exported_at: datetime, locks: CycleLocks, now: datetime) -> None:
    if exported_at < locks.export_due:
        raise ScoreError(
            f"exported_at is {exported_at}, and that is before the time of the export, "
            f"{locks.export_due:%Y-%m-%d %H:%M} UTC. Export again"
        )
    if exported_at > now:
        raise ScoreError(f"exported_at is {exported_at}, and that is after this clock")


def check_same_export(store: Records, runs: Mapping[int, RunRecord], export: Export) -> None:
    """Refuse another export than the one of the cycle's first logged run."""
    kept_run = first_run(runs)
    if kept_run is None:
        return
    number, first = kept_run
    if not first.is_of(export):
        told = f"run {number} of this cycle read another export, and a cycle keeps its first one"
        if (gone := store.deleted(first.data_version)) is not None:
            raise ScoreError(f"{told}. But {gone}")
        kept = store.root / "exports" / first.data_version
        counts = f"{counts_file(first.counts_sha256)} as {COUNTS_FILE}"
        if first.estimates_sha256 is not None:
            estimates = f"{estimates_file(first.estimates_sha256)} as {ESTIMATES_FILE}"
            files = f"{MATCHES_FILE}, {counts}, and {estimates}"
        else:
            files = f"{MATCHES_FILE}, and {counts}"
            if export.estimates is not None:
                files += f". That export had no {ESTIMATES_FILE}, so leave that file out"
        raise ScoreError(f"{told}. Copy its files from {kept} into an empty data folder: {files}")


def check_looked(store: Records, cycle: int, runs: Mapping[int, RunRecord], export: Export) -> None:
    """Refuse the answer of a look (METHOD.md section 13) at a list that was never written."""
    for number, run in runs.items():
        listed = store.run_folder(cycle, number) / SUBMITTERS_FILE
        if run.matches_sha256 == export.matches_sha256 and listed.is_file():
            return
    raise ScoreError(
        "no list of the matches per submitter was written for this export, so nobody can have "
        "looked at it. Run the same command without --submitter-check first"
    )


def read_earlier(
    store: Records,
    cycle: int,
    result: ScoreRecord | None,
    late: Collection[int] = (),
    since: int | None = None,
    reports: Mapping[int, PublicReport] | None = None,
    made_at: datetime = _ANY_TIME,
) -> Earlier:
    """The history that the cycle's lock fixed, and the exports of the cycles before it.

    They start with that of the cycle since, or of the previous one. reports are the public ones
    by cycle, and result is that of the first cycle when they lack it. late are the cycles that
    were declared "locked late", which have no export. made_at is when the export that is scored
    was made.
    """
    lock = decode(LockRecord, store.lock(cycle))
    deleted = store.deleted_history(cycle, lock.data_version)
    history = None if deleted is not None else _locked_history(store, lock)
    codes = own_codes(store, cycle)
    previous = previous_cycle(cycle, late)
    first = previous if since is None else since
    counting = [] if first is None else [one for one in range(first, cycle) if one not in late]
    public = dict(reports or {})
    if result is not None and first is not None:
        public.setdefault(first, PublicReport(result))
    logs = {one: read_run_records(store, one) for one in counting}
    read = {one: _reads(one, log, public.get(one)) for one, log in logs.items()}
    kept, rows = cache(partial(_still_kept, store)), cache(_read_if_possible)
    bases = {one: _base(store, one, read, public, made_at, kept, rows) for one in counting}
    for base in bases.values():
        codes |= frozenset() if base.export is None else base.export.codes
    if previous is not None and bases[previous].export is None:
        # Its runs read codes all the same.
        log = logs[previous]
        runs = [one.run for one in read[previous]]
        there = map(kept, [*runs, first_scoring_run(log), next(iter(log.values()), None)])
        codes |= next((_codes_of(one) for one in there if one is not None), frozenset())
    return Earlier(None if history is None else tuple(history), bases, codes, deleted)


def own_codes(store: Records, cycle: int) -> frozenset[str]:
    """The codes of what the cycle's own lock and runs read, as far as no rule had it deleted."""
    lock = decode(LockRecord, store.lock(cycle))
    deleted = store.deleted_history(cycle, lock.data_version)
    return _history_codes(() if deleted is not None else _locked_history(store, lock)).union(
        _lock_codes(store, lock),
        _run_codes(store, read_run_records(store, cycle).values()),
    )


@dataclass(frozen=True)
class _Read:
    """The export that a run of a cycle read, which was made at the latest at this time.

    run is None for a result that another machine made.
    """

    cycle: int
    run: RunRecord | None
    by: datetime


def _reads(cycle: int, log: Mapping[int, RunRecord], report: PublicReport | None) -> list[_Read]:
    """The exports that can stand for a cycle, or none when this log does not know them."""
    result = None if report is None else report.result
    sha256 = None if result is None else result.matches_sha256
    found = [
        _Read(
            cycle,
            run,
            min(
                one.started_at
                for one in log.values()
                if (one.matches_sha256, one.counts_sha256)
                == (run.matches_sha256, run.counts_sha256)
            ),
        )
        for run in runs_to_compare(log, sha256, () if report is None else report.deviations)
    ]
    return [_Read(cycle, None, result.decided_at)] if result is not None and not found else found


def _base(
    store: Records,
    window: int,
    read: Mapping[int, Sequence[_Read]],
    public: Collection[int],
    made_at: datetime,
    kept: Callable[[RunRecord | None], Export | None],
    rows: Callable[[Export], ScoringExport | None],
) -> Base:
    """The newest export that a public report on this window was made from.

    Each report on this cycle or a later one covers the window, up to its export. Without one it
    is the export of the cycle's own run. One that was made after made_at never is, because the
    changes would be counted backwards. When the newest is gone, only a newer one of a cycle
    without a report can stand for it: since an older one, some changes were reported already.
    """
    # Of a deleted export only the day is known. So the newest is the one that can be the newest.
    covering = [one for one in read if one >= window and one in public]
    choice = [one for cycle in covering or [window] for one in read[cycle]]
    newest, made, later = None, _NO_TIME, False
    # The time by which one was made spares reading each old export.
    for one in sorted(choice, key=lambda one: (one.by, one.cycle), reverse=True):
        if one.by <= made:
            break
        first, last = _made(store, kept(one.run), one)
        if first > made_at:
            later = True
        elif last > made:
            newest, made = one, last
    if newest is None:
        return Base(None, window, made_later=later)
    export = kept(newest.run)
    if export is not None and (found := rows(export)) is not None:
        return Base(found, newest.cycle)
    others = [
        one for cycle in read if cycle > window and cycle not in public for one in read[cycle]
    ]
    there = [
        (_made(store, export, one)[1], one, export) for one in others if (export := kept(one.run))
    ]
    for moment, one, other in sorted(there, key=lambda found: found[0]):
        if made < moment <= made_at and (found := rows(other)) is not None:
            return Base(found, one.cycle, instead_of=newest.cycle)
    return Base(None, window, unreadable=export is not None)


def _made(store: Records, export: Export | None, read: _Read) -> tuple[datetime, datetime]:
    """The first and the last moment at which an export can have been made.

    One that is there says it itself, or else it counts as made when the first run on it began.
    One that is gone was made before that, and on the day that the record of its deletion gives.
    """
    if export is None:
        return _made_and_deleted(store, read)
    try:
        made = parse_counts(export.counts or b"", export).exported_at
    except UnreadableCountsError as error:
        made = error.exported_at
    except WindowCountsError:
        made = None
    made = read.by if made is None or made.utcoffset() is None else made
    return made, made


def _made_and_deleted(store: Records, read: _Read) -> tuple[datetime, datetime]:
    run = read.run
    if run is None:
        return _NO_TIME, read.by
    records = [
        one for one in store.deletions(run.data_version) if one.matches_sha256 == run.matches_sha256
    ]
    if not records:
        return _NO_TIME, read.by
    start = datetime.combine(min(one.first_day for one in records), time.min, UTC)
    # Exports with the same rows share a folder, and a record has the day of the first of them.
    # So this one can be of a later day, unless the record has no other file of counts. The counts
    # say when an export was made, so files of estimates beside them do not matter.
    folder = f"exports/{run.data_version}/"
    alone = {MATCHES_FILE, counts_file(run.counts_sha256)}
    named = (
        {name.removeprefix(folder) for name in one.files if name.startswith(folder)}
        for one in records
    )
    if any({one for one in names if not is_estimates_file(one)} != alone for names in named):
        return start, read.by
    return start, min(start + timedelta(days=1, microseconds=-1), read.by)


def known_codes(store: Records, cycle: int) -> frozenset[str]:
    """Every code that a person who writes about a locked cycle can have in mind.

    They are those of the lock's history, and of every export that is still kept and that the
    lock, a count or a run of the cycle names, or a run of a cycle before it. An export can be
    deleted, and then its history and the form of a code have to do. A score asks for more.
    """
    lock = read_lock(store, cycle)
    named = {(lock.data_version, lock.matches_sha256, None, None)}
    for count in read_runs(store, cycle):
        named.add((count.data_version, count.matches_sha256, None, None))
    # Also of the cycles before the last one: after a cycle that ended without a report, the
    # next report compares with their exports.
    for one in range(1, cycle + 1):
        for run in read_run_records(store, one).values():
            named.add(_hashes(run))
    deleted = store.deleted_history(cycle, lock.data_version)
    codes = _history_codes(() if deleted is not None else _locked_history(store, lock))
    for hashes in named:
        codes |= _codes_of_file(store.kept_files(*hashes))
    return codes


def _codes_of_file(data: bytes | None) -> frozenset[str]:
    """The codes of a matches.csv, by their form alone when this version cannot read it."""
    if data is None:
        return frozenset()
    try:
        return codes_in(data)
    except InputError:
        return codes_of_any_file(data)


def _locked_history(store: Records, lock: LockRecord) -> list[Match]:
    data = store.history(lock.cycle)
    if hashlib.sha256(data).hexdigest() != lock.history.sha256:
        raise ScoreError(f"the history of cycle {lock.cycle} in {store.root} is not the locked one")
    return parse_rows(data, HISTORY_FILE, SCHEDULE_COLUMNS, parse_schedule_cells)


def _history_codes(history: Iterable[Match]) -> frozenset[str]:
    return frozenset(
        code for match in history for code in (match.match_id, *match.team_a, *match.team_b)
    )


def _still_kept(store: Records, run: RunRecord | None) -> Export | None:
    """The export of a run of an earlier cycle. METHOD.md section 14 lets one be deleted."""
    if run is None:
        return None
    try:
        return run.kept_export(store)
    except MissingExportError:
        return None


def _read_if_possible(export: Export) -> ScoringExport | None:
    """The rows, or None when another version made a run of an export that this one cannot read."""
    try:
        return parse_export(export)
    except InputError:
        return None


def _codes_of(export: Export) -> frozenset[str]:
    """The codes of an export, and all that have the form of one when it cannot be read."""
    found = _read_if_possible(export)
    if found is not None:
        return found.codes
    return codes_of_any_file(export.matches)


def _lock_codes(store: Records, lock: LockRecord) -> frozenset[str]:
    """The codes of the export that the lock read, or none once a rule had it deleted."""
    try:
        export = store.kept_export(lock.data_version, lock.matches_sha256)
    except DeletedExportError:
        return frozenset()
    # Read as a lock reads it, because a score asks more of an export.
    return codes_in(export.matches)


def _run_codes(store: Records, runs: Iterable[RunRecord]) -> frozenset[str]:
    """The codes of every export that these runs read and no rule had deleted, each read once."""
    exports = {run.matches_sha256: run for run in runs}
    return frozenset().union(*(_kept_codes(store, run) for run in exports.values()))


def _kept_codes(store: Records, run: RunRecord) -> frozenset[str]:
    try:
        return _codes_of(run.kept_export(store))
    except DeletedExportError:
        # A deletion that stopped halfway can have left the matches, which go last.
        return _codes_of_file(store.kept_files(*_hashes(run)))


def _hashes(run: RunRecord) -> tuple[str, str, str, str | None]:
    """What names the files of the export that a run read, as Records.kept_files takes it."""
    return run.data_version, run.matches_sha256, run.counts_sha256, run.estimates_sha256


def history_changes(
    earlier: Earlier, records: Iterable[MatchRecord], lock_date: date
) -> tuple[int, int] | None:
    """How many history matches were added and removed since the lock, or None if it is gone."""
    if earlier.history is None:
        return None
    then = {match.match_id for match in earlier.history}
    now = {one.match.match_id for one in records if one.match.played_on <= lock_date}
    return len(now - then), len(then - now)


@dataclass(frozen=True)
class WindowChanges:
    """How the windows of the earlier cycles changed.

    not_compared are the older cycles without an export, and made_later all those of which every
    export was made after the one that is scored.
    """

    previous: PreviousWindow | None
    older: tuple[PreviousWindow, ...]
    not_compared: tuple[int, ...]
    made_later: tuple[int, ...]


def window_changes(
    earlier: Earlier, found: ScoringExport, locks: CycleLocks, scored: Collection[int]
) -> WindowChanges:
    """How each earlier window changed since the export of the last report that covered it.

    That report has the changes up to its export. A public deviation beside a result is passed
    by, so a change that its report has can be given again. scored are the cycles that have a
    locked result on origin.
    """
    windows = [*locks.older_windows]
    before, stop = locks.previous, locks.lock.previous
    if before is not None and stop is not None:
        windows.append(OlderWindow(before.cycle, before.window_start, stop.played_on))
    changes = {}
    for window in windows:
        base = earlier.bases[window.cycle]
        if base.export is None:
            continue
        then = base.export.window_ids(window.start, window.stop)
        now = found.window_ids(window.start, window.stop)
        changes[window.cycle] = PreviousWindow(
            window.cycle,
            len(then - now),
            len(now - then),
            window.cycle in scored,
            base.since,
            base.instead_of,
        )
    previous = None if before is None else changes.pop(before.cycle, None)
    missing = (one.cycle for one in locks.older_windows if one.cycle not in changes)
    later = (cycle for cycle, base in earlier.bases.items() if base.made_later)
    return WindowChanges(previous, tuple(changes.values()), tuple(missing), tuple(later))
