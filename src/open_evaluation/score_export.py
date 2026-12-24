# SPDX-License-Identifier: AGPL-3.0-or-later
"""The export that a cycle is scored on, and what changed in it since earlier ones."""

import hashlib
from collections.abc import Callable, Collection, Iterable, Mapping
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
from .records import HISTORY_FILE, Export, MissingExportError, Records
from .run_record import RunRecord, first_run, first_scoring_run, read_run_records
from .schedule import SCHEDULE_COLUMNS, codes_in, parse_schedule
from .score_record import ScoreRecord
from .score_sources import CycleLocks, ScoreError
from .typed_json import decode
from .window_counts import (
    UnreadableCountsError,
    WindowCounts,
    check_disputed,
    check_withheld,
    parse_window_counts,
)
from .withheld import WithheldMatch, parse_withheld


@dataclass(frozen=True)
class ScoringExport:
    """An export with its rows read."""

    export: Export
    records: tuple[MatchRecord, ...]
    withheld: tuple[WithheldMatch, ...]

    @property
    def codes(self) -> frozenset[str]:
        return input_codes(self.records, self.withheld)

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

    scored is the one that the previous cycle was scored on, or None when this machine
    does not have it, or has it and cannot read it, which is unreadable.
    codes are those of every export that the records name for the cycle, because a person
    can have any of them in mind when writing a reason.
    """

    history: tuple[Match, ...]
    scored: ScoringExport | None
    codes: frozenset[str]
    unreadable: bool = False


def parse_export(export: Export) -> ScoringExport:
    records = parse_matches(export.matches)
    withheld = parse_withheld(export.withheld or b"", {one.match.match_id for one in records})
    return ScoringExport(export, tuple(records), tuple(withheld))


def read_export_for(
    export: Export, locks: CycleLocks, now: datetime
) -> tuple[ScoringExport, WindowCounts]:
    """The rows and the counts, once the export is one that this cycle can be scored on now.

    The counts come first. They name the other two files, so a file that was mixed up or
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
    check_withheld(counts, found.withheld)
    check_disputed(counts, found.withheld)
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
        kept = store.root / "exports" / first.data_version
        raise ScoreError(
            f"run {number} of this cycle read another export, and a cycle keeps its first one. "
            f"Copy its files from {kept} into an empty data folder: matches.csv, "
            f"withheld-{first.withheld_sha256[:12]}.csv as withheld.csv, and "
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


def read_earlier(store: Records, cycle: int, result: ScoreRecord | None) -> Earlier:
    """The history that the cycle's lock fixed, and the export of the cycle before it.

    result is the public one of the cycle before. Only a run on its export stands for it.
    """
    lock = decode(LockRecord, store.lock(cycle))
    history = _locked_history(store, lock)
    runs = read_run_records(store, cycle - 1) if cycle > 1 else {}
    of_result = {
        number: run
        for number, run in runs.items()
        if result is None or run.matches_sha256 == result.matches_sha256
    }
    before = first_scoring_run(of_result)
    kept = _still_kept(store, before)
    scored = None if kept is None else _read_if_possible(kept)
    # A run that does not stand for the result still read codes.
    read = kept or _still_kept(store, first_scoring_run(runs) or next(iter(runs.values()), None))
    codes = _history_codes(history).union(
        _lock_codes(store, lock),
        _run_codes(store, read_run_records(store, cycle).values()),
        _codes_of(read) if read is not None else (),
    )
    unreadable = kept is not None and scored is None
    return Earlier(tuple(history), scored, codes, unreadable)


def known_codes(store: Records, cycle: int) -> frozenset[str]:
    """Every code that a person who writes about a locked cycle can have in mind.

    They are those of the lock's history, and of every export that is still kept and that the
    lock, a count or a run of the cycle names, or a run of the cycle before. An export can be
    deleted, and then its history and the form of a code have to do. A score asks for more.
    """
    lock = read_lock(store, cycle)
    named = {(lock.data_version, lock.matches_sha256, lock.withheld_sha256, None)}
    for count in read_runs(store, cycle):
        named.add((count.data_version, count.matches_sha256, count.withheld_sha256, None))
    for one in (cycle, cycle - 1):
        for run in read_run_records(store, one).values():
            named.add(
                (run.data_version, run.matches_sha256, run.withheld_sha256, run.counts_sha256)
            )
    codes = _history_codes(_locked_history(store, lock))
    for hashes in named:
        matches, withheld = store.kept_files(*hashes)
        codes |= _codes_of_file(matches, codes_in) | _codes_of_file(withheld, _withheld_codes)
    return codes


def _codes_of_file(data: bytes | None, read: Callable[[bytes], frozenset[str]]) -> frozenset[str]:
    """The codes of a file, by their form alone when this version cannot read it."""
    if data is None:
        return frozenset()
    try:
        return read(data)
    except InputError:
        return codes_of_any_file(data)


def _withheld_codes(data: bytes) -> frozenset[str]:
    return frozenset(
        code for row in parse_withheld(data, ()) for code in (row.match_id, row.chain_id)
    )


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
    return codes_of_any_file(export.matches) | codes_of_any_file(export.withheld or b"")


def _lock_codes(store: Records, lock: LockRecord) -> frozenset[str]:
    """The codes of the export that the lock read, withheld ones too."""
    export = store.kept_export(lock.data_version, lock.matches_sha256, lock.withheld_sha256)
    # Read as a lock reads it, because a score asks more of an export.
    matches = {match.match_id for match in parse_schedule(export.matches)}
    withheld = parse_withheld(export.withheld or b"", matches)
    return codes_in(export.matches).union(*((row.match_id, row.chain_id) for row in withheld))


def _run_codes(store: Records, runs: Iterable[RunRecord]) -> frozenset[str]:
    """The codes of every export that these runs read, each read once."""
    exports = {(run.matches_sha256, run.withheld_sha256): run for run in runs}
    return frozenset().union(*(_codes_of(run.kept_export(store)) for run in exports.values()))


def history_changes(
    earlier: Earlier, records: Iterable[MatchRecord], lock_date: date
) -> tuple[int, int]:
    """How many history matches were added and removed since the lock."""
    then = {match.match_id for match in earlier.history}
    now = {one.match.match_id for one in records if one.match.played_on <= lock_date}
    return len(now - then), len(then - now)


def previous_window(
    earlier: Earlier, found: ScoringExport, locks: CycleLocks, scored: Collection[int]
) -> PreviousWindow | None:
    """How the previous cycle's window changed since the export that it was scored on.

    scored are the cycles that have a locked result on origin.
    """
    before, stop = locks.previous, locks.lock.previous
    if earlier.scored is None or before is None or stop is None:
        return None
    then = earlier.scored.window_ids(before.window_start, stop.played_on)
    now = found.window_ids(before.window_start, stop.played_on)
    has_result = before.cycle in scored
    return PreviousWindow(before.cycle, len(then - now), len(now - then), has_result)


def older_windows(
    earlier: Earlier, found: ScoringExport, locks: CycleLocks, scored: Collection[int]
) -> tuple[PreviousWindow, ...]:
    """How the windows before the previous one changed since the previous cycle's export.

    The report of the previous cycle has every change up to that export, so each change
    is reported once.
    """
    if earlier.scored is None:
        return ()
    changes = []
    for window in locks.older_windows:
        then = earlier.scored.window_ids(window.start, window.stop)
        now = found.window_ids(window.start, window.stop)
        has_result = window.cycle in scored
        changes.append(PreviousWindow(window.cycle, len(then - now), len(now - then), has_result))
    return tuple(changes)
