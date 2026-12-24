# SPDX-License-Identifier: AGPL-3.0-or-later
"""Records folders with locks, counts and kept exports, made without a repository.

Every match is invented. Each group of four players has six matches before the lock, which
is more than the burn-in of five, so every league match of the window is scored.
"""

import hashlib
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from open_engine import Config, Match, ScoringType, prequential_predictions

from conftest import csv_bytes, match_row, player
from lock_repo import at
from open_evaluation.count import CountRun
from open_evaluation.dataset import parse_matches
from open_evaluation.lock_correction import LockCorrection
from open_evaluation.lock_record import EngineLock, LockRecord
from open_evaluation.monitor import LeftAlone, Monitored, run_monitor
from open_evaluation.records import Export, Records
from open_evaluation.run_record import RunRecord
from open_evaluation.typed_json import encode
from open_evaluation.window import Stop
from test_lock_record import FIRST

type Row = dict[str, str]

FEW = 20  # resamples
LOCK_DATE = date(2027, 3, 1)
MONDAYS = tuple(LOCK_DATE + timedelta(weeks=week) for week in range(1, 6))
NOW = datetime(2027, 3, 30, 12, 0, 5, tzinfo=UTC)
CFG = Config.published("v1")
# The digest and the fingerprint that METHOD.md section 4 names.
ENGINE = EngineLock(
    kind="release",
    version="1.0.0",
    wheel_sha256="403201b8d2e543726e322adef2d96dadeb58d067fd703bb7f02f71766133c9c3",
    package_sha256=None,
    installed_files_sha256="b3452fe1ae75a39e676638fd18fabf0b5f4c5ba777e92c8a874dc92f656de4f9",
    parameter_set="v1",
    parameter_fingerprint="f9149f3c38a01efc",
)
OTHER_ENGINE = replace(ENGINE, installed_files_sha256="e" * 64)
COMMIT = "a" * 40
GROUPS = 25
CALM = ("11-8", "11-9", "8-11", "11-7", "7-11")
UPSET = ("4-11",)


def league_row(number: int, group: int, day: date, games: str, **changes: str) -> Row:
    """A league match between the two fixed teams of a group of four players."""
    one, two, three, four = (player(4 * group + place) for place in (1, 2, 3, 4))
    row = match_row(
        number,
        played_on=str(day),
        match_type="league",
        best_of="1",
        games=games,
        team_a=f"{one};{two}",
        team_b=f"{three};{four}",
        confirmed_by=f"{one};{three}",
        submitter=one,
    )
    return row | changes


def _history(games: Callable[[int], str]) -> list[Row]:
    return [
        league_row(1 + GROUPS * day + group, group, date(2027, 2, 10 + day), games(day + group))
        for day in range(6)
        for group in range(GROUPS)
    ]


# In one, team A always won by far. In the other, the teams took turns.
STRONG_HISTORY = _history(lambda number: "11-1")
EVEN_HISTORY = _history(lambda number: ("11-8", "8-11")[number % 2])


def spread(first: date, last: date, count: int) -> list[date]:
    """The dates of this many matches, evenly from the first day to the last."""
    days = (last - first).days + 1
    return [first + timedelta(days=place * days // count) for place in range(count)]


def window_rows(days: Iterable[date], scores: Sequence[str], start: int = 1001) -> list[Row]:
    """One match for each date, for one group after the other."""
    return [
        league_row(start + place, place % GROUPS, day, scores[place % len(scores)])
        for place, day in enumerate(days)
    ]


def record_of(cycle: int = 1, lock_date: date = LOCK_DATE, **changes: object) -> LockRecord:
    """The lock record of a cycle, with the installed engine as its release."""
    record = replace(
        FIRST,
        cycle=cycle,
        lock_date=lock_date,
        window_start=lock_date + timedelta(days=1),
        locked_release=ENGINE,
    )
    return replace(record, **changes)


@dataclass(frozen=True)
class Folder:
    """A records folder, and what a test puts into it."""

    root: Path

    @property
    def store(self) -> Records:
        return Records(self.root)

    def lock(self, record: LockRecord | None = None) -> LockRecord:
        record = record or record_of()
        self.store.write_pending(record.cycle, COMMIT, encode(record), b"history")
        self.store.finish(record.cycle, COMMIT)
        return record

    def correct(self, original: LockRecord, lock: LockRecord, *, finished: bool = True) -> None:
        """The first correction of a lock, which relock did or did not finish."""
        cycle = original.cycle
        correction = LockCorrection(
            cycle=cycle,
            number=1,
            corrects="b" * 40,
            corrected_at=datetime(2027, 3, 4, 17, 5, 9, tzinfo=UTC),
            reason="The digest was of another folder.",
            first_score="not_started",
            lock=lock,
        )
        self.store.write_pending_correction(cycle, 1, COMMIT, encode(correction))
        if finished:
            self.store.finish_correction(cycle, 1, COMMIT)

    def count(
        self, day: date, rows: Sequence[Row] | bytes, stop: date | None = None, cycle: int = 1
    ) -> CountRun:
        """A count of an export with these rows, which is kept."""
        export = Export(rows if isinstance(rows, bytes) else csv_bytes(*rows), None)
        run = CountRun(
            cycle=cycle,
            run_at=at(day, hour=8),
            data_version=export.data_version,
            matches_sha256=export.matches_sha256,
            withheld_sha256=None,
            rows_after_run_date=0,
            eligible_in_window=0,
            missed_mondays=(),
            stop=None if stop is None else Stop(stop, True, day, export.data_version),
        )
        self.store.keep_export(export)
        self.store.write_count(cycle, day, encode(run))
        return run

    def export_file(self, run: CountRun) -> Path:
        return self.root / "exports" / run.data_version / "matches.csv"

    def log_run(self, kind: str, cycle: int = 1, *, report: bool) -> int:
        """Log a score run that wrote its report, or that did not."""
        record = RunRecord(
            kind=kind,
            started_at=NOW,
            reason=None,
            deviation_number=1 if kind == "deviation" else None,
            commit=COMMIT,
            package_version="0.1.0",
            package_sha256="9" * 64,
            data_version="a" * 12,
            matches_sha256="a" * 64,
            withheld_sha256="b" * 64,
            counts_sha256="c" * 64,
            submitter_check=None,
            resamples=None,
        )
        number = self.store.add_run(cycle, encode(record))
        if report:
            self.store.write_run_file(cycle, number, "report/report.md", b"# Report\n")
        return number

    def monitor(self, now: datetime = NOW, **options: object) -> list[Monitored | LeftAlone]:
        chosen = {"clock": lambda: now, "resamples": FEW} | options
        return list(run_monitor(self.root, **chosen))

    def files(self, cycle: int = 1) -> dict[str, bytes]:
        """The monitoring records of a cycle, read without the code under test."""
        folder = self.root / "monitoring" / f"cycle-{cycle:02d}"
        return {path.name: path.read_bytes() for path in sorted(folder.glob("*"))}


def ledger_of(rows: Sequence[Row], last: date) -> list[Match]:
    """The matches through a date, in the engine's order of play."""
    found = (record.match for record in parse_matches(csv_bytes(*rows)))
    return [match for match in found if match.played_on <= last]


def favourite_biases(ledger: Sequence[Match], cfg: Config = CFG) -> dict[str, float]:
    """The favourite's actual minus expected share of the points, from section 5's words."""
    expected = {
        one.match_id: one.expected
        for one in prequential_predictions(
            ledger, cfg=cfg, scoring=ScoringType.SIDE_OUT, burn_in_matches=0, mode="scheduled"
        )
    }
    found = {}
    for match in ledger:
        if match.match_id in expected:
            ours = sum(a for a, _ in match.games)
            actual = ours / sum(a + b for a, b in match.games)
            share = expected[match.match_id]
            found[match.match_id] = actual - share if share >= 0.5 else (1 - actual) - (1 - share)
    return found


def sha256(rows: Sequence[Row]) -> str:
    return hashlib.sha256(csv_bytes(*rows)).hexdigest()
