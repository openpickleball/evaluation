# SPDX-License-Identifier: AGPL-3.0-or-later
"""The export that a cycle is scored on, and what changed in it since earlier ones."""

import hashlib
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime

from open_engine import Match

from .count import read_runs
from .dataset import InputError, MatchRecord, parse_matches, parse_rows, parse_schedule_cells
from .deviations import PreviousWindow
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
)
from .run_record import (
    RunRecord,
    first_run,
    first_scoring_run,
    read_run_records,
    run_of_result,
)
from .schedule import SCHEDULE_COLUMNS, codes_in
from .score_record import ScoreRecord
from .score_sources import CycleLocks, OlderWindow, ScoreError, previous_cycle
from .typed_json import decode
from .window_counts import (
    UnreadableCountsError,
    WindowCounts,
    check_disputed,
    parse_window_counts,
)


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
class Earlier:
    """What was read from earlier exports.

    exports are those that the earlier cycles were scored on, by cycle and in order, from the
    first that a window is compared with up to the previous cycle's. One is None when this
    machine does not have it, or has it and cannot read it. For the previous cycle's the
    latter is unreadable.
    codes are those of every export that the records name for the cycle, because a person
    can have any of them in mind when writing a reason. history is None once it was deleted
    with its export, and history_deleted is then that deletion.
    """

    history: tuple[Match, ...] | None
    exports: Mapping[int, ScoringExport | None]
    codes: frozenset[str]
    unreadable: bool = False
    history_deleted: Deletion | None = None

    @property
    def scored(self) -> ScoringExport | None:
        """The export of the previous cycle."""
        return next(reversed(self.exports.values()), None)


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
        raise ScoreError(
            f"{told}. Copy its files from {kept} into an empty data folder: matches.csv, and "
            f"window_counts-{first.counts_sha256[:12]}.json as window_counts.json"
        )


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
    deviation: int | None = None,
) -> Earlier:
    """The history that the cycle's lock fixed, and the exports of the cycles before it.

    They start with that of the cycle since, or of the previous one. result is the public one
    of that first cycle, and only a run on its export stands for it. deviation is the number of
    its last public one, whose run stands for it when it has no result. late are the cycles that
    were declared "locked late", which have no export.
    """
    lock = decode(LockRecord, store.lock(cycle))
    deleted = store.deleted_history(cycle, lock.data_version)
    history = None if deleted is not None else _locked_history(store, lock)
    codes = _history_codes(history or ()).union(
        _lock_codes(store, lock),
        _run_codes(store, read_run_records(store, cycle).values()),
    )
    exports: dict[int, ScoringExport | None] = {}
    unreadable = False
    previous = previous_cycle(cycle, late)
    first = previous if since is None else since
    for one in () if first is None else range(first, cycle):
        if one in late:
            continue
        runs = read_run_records(store, one)
        # Only the first one can have a public report.
        sha256 = result.matches_sha256 if result is not None and one == first else None
        public = deviation if one == first else None
        kept = _still_kept(store, run_of_result(runs, sha256, public))
        exports[one] = None if kept is None else _read_if_possible(kept)
        unreadable = kept is not None and exports[one] is None
        # A run that does not stand for the result still read codes.
        any_run = first_scoring_run(runs) or next(iter(runs.values()), None)
        read = kept or _still_kept(store, any_run)
        codes |= _codes_of(read) if read is not None else frozenset()
    return Earlier(None if history is None else tuple(history), exports, codes, unreadable, deleted)


def known_codes(store: Records, cycle: int) -> frozenset[str]:
    """Every code that a person who writes about a locked cycle can have in mind.

    They are those of the lock's history, and of every export that is still kept and that the
    lock, a count or a run of the cycle names, or a run of a cycle before it. An export can be
    deleted, and then its history and the form of a code have to do. A score asks for more.
    """
    lock = read_lock(store, cycle)
    named = {(lock.data_version, lock.matches_sha256, None)}
    for count in read_runs(store, cycle):
        named.add((count.data_version, count.matches_sha256, None))
    # Also of the cycles before the last one: after a cycle that ended without a report, the
    # next report compares with their exports.
    for one in range(1, cycle + 1):
        for run in read_run_records(store, one).values():
            named.add((run.data_version, run.matches_sha256, run.counts_sha256))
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
        return _codes_of_file(
            store.kept_files(run.data_version, run.matches_sha256, run.counts_sha256)
        )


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
    """How the windows of the earlier cycles changed. not_compared are cycles without an export."""

    previous: PreviousWindow | None
    older: tuple[PreviousWindow, ...]
    not_compared: tuple[int, ...]


def window_changes(
    earlier: Earlier, found: ScoringExport, locks: CycleLocks, scored: Collection[int]
) -> WindowChanges:
    """How each earlier window changed since the export of the last report that covered it.

    That report has every change up to its export, so each change is reported once. A window
    that no report covered is compared with the export of its own cycle. When such an export is
    gone, the next one that is there stands for it. scored are the cycles that have a locked
    result on origin.
    """
    windows = [*locks.older_windows]
    before, stop = locks.previous, locks.lock.previous
    if before is not None and stop is not None:
        windows.append(OlderWindow(before.cycle, before.window_start, stop.played_on))
    changes = {}
    for window in windows:
        after = [one for one in earlier.exports if one >= window.cycle]
        since = next((one for one in after if earlier.exports[one] is not None), None)
        if since is None:
            continue
        then = earlier.exports[since].window_ids(window.start, window.stop)
        now = found.window_ids(window.start, window.stop)
        changes[window.cycle] = PreviousWindow(
            window.cycle,
            len(then - now),
            len(now - then),
            window.cycle in scored,
            since,
            None if since == after[0] else after[0],
        )
    previous = None if before is None else changes.pop(before.cycle, None)
    missing = (one.cycle for one in locks.older_windows if one.cycle not in changes)
    return WindowChanges(previous, tuple(changes.values()), tuple(missing))
