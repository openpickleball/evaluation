# SPDX-License-Identifier: AGPL-3.0-or-later
"""The export that a cycle is scored on, and what changed in it since earlier ones."""

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from open_engine import Match

from .dataset import MatchRecord, parse_matches, parse_rows, parse_schedule_cells
from .deviations import PreviousWindow
from .lock_record import LockRecord
from .publish import input_codes
from .records import HISTORY_FILE, Export, Records, read_scoring_export
from .run_record import RunRecord, first_scoring_run, read_run_records
from .schedule import SCHEDULE_COLUMNS
from .score_sources import CycleLocks, ScoreError
from .typed_json import decode
from .window_counts import WindowCounts, parse_window_counts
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
    """What was read from earlier exports. scored is the one of the previous cycle."""

    history: tuple[Match, ...]
    scored: ScoringExport | None

    @property
    def codes(self) -> frozenset[str]:
        codes = {match.match_id for match in self.history}.union(
            *(match.team_a + match.team_b for match in self.history)
        )
        return codes | (self.scored.codes if self.scored else frozenset())


def parse_export(export: Export) -> ScoringExport:
    records = parse_matches(export.matches)
    withheld = parse_withheld(export.withheld or b"", {one.match.match_id for one in records})
    return ScoringExport(export, tuple(records), tuple(withheld))


def read_export_for(
    data: Path, locks: CycleLocks, now: datetime
) -> tuple[ScoringExport, WindowCounts]:
    """The export in the data folder, once it is one that this cycle can be scored on now."""
    export = read_scoring_export(data)
    found = parse_export(export)
    counts = parse_window_counts(
        export.counts or b"", export, locks.lock.window_start, locks.stopped.played_on
    )
    if counts.exported_at < locks.export_due:
        raise ScoreError(
            f"exported_at is {counts.exported_at}, and that is before the time of the export, "
            f"{locks.export_due:%Y-%m-%d %H:%M} UTC. Export again"
        )
    if counts.exported_at > now:
        raise ScoreError(f"exported_at is {counts.exported_at}, and that is after this clock")
    return found, counts


def check_same_export(store: Records, runs: Mapping[int, RunRecord], export: Export) -> None:
    """Refuse another export than the one of the cycle's first logged run."""
    if not runs:
        return
    number, first = next(iter(runs.items()))
    if not first.is_of(export):
        kept = store.root / "exports" / first.data_version
        raise ScoreError(
            f"run {number} of this cycle read another export, and a cycle keeps its first one. "
            f"Copy its files from {kept} into an empty data folder: matches.csv, "
            f"withheld-{first.withheld_sha256[:12]}.csv as withheld.csv, and "
            f"window_counts-{first.counts_sha256[:12]}.json as window_counts.json"
        )


def read_earlier(store: Records, cycle: int) -> Earlier:
    """The history that the cycle's lock fixed, and the export of the cycle before it."""
    lock = decode(LockRecord, store.lock(cycle))
    data = store.history(cycle)
    if hashlib.sha256(data).hexdigest() != lock.history.sha256:
        raise ScoreError(f"the history of cycle {cycle} in {store.root} is not the locked one")
    history = parse_rows(data, HISTORY_FILE, SCHEDULE_COLUMNS, parse_schedule_cells)
    before = first_scoring_run(read_run_records(store, cycle - 1)) if cycle > 1 else None
    scored = None if before is None else parse_export(before.kept_export(store))
    return Earlier(tuple(history), scored)


def history_changes(
    earlier: Earlier, records: Iterable[MatchRecord], lock_date: date
) -> tuple[int, int]:
    """How many history matches were added and removed since the lock."""
    then = {match.match_id for match in earlier.history}
    now = {one.match.match_id for one in records if one.match.played_on <= lock_date}
    return len(now - then), len(then - now)


def previous_window(
    earlier: Earlier, found: ScoringExport, locks: CycleLocks
) -> PreviousWindow | None:
    """How the previous cycle's window changed since the export that it was scored on."""
    before, stop = locks.previous, locks.lock.previous
    if earlier.scored is None or before is None or stop is None:
        return None
    then = earlier.scored.window_ids(before.window_start, stop.played_on)
    now = found.window_ids(before.window_start, stop.played_on)
    return PreviousWindow(before.cycle, len(then - now), len(now - then))
