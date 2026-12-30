# SPDX-License-Identifier: AGPL-3.0-or-later
"""The weekly count of the open window, from METHOD.md section 8."""

import argparse
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from open_engine import Config, ConfigError

from . import OpenEvalError
from .clock import CLOSING_HOUR, Clock, session_date, utc_now
from .cycle_plan import cycle_label
from .eligibility import (
    RALLY_DOUBLES,
    RALLY_SINGLES,
    SIDE_OUT_DOUBLES,
    SIDE_OUT_SINGLES,
    Group,
)
from .lock_correction import lock_in_force, unfinished_hint
from .lock_record import LockRecord
from .output import say
from .records import ExistingRecordError, Records, open_records, read_export
from .schedule import parse_schedule
from .typed_json import decode, encode
from .window import TARGET, Stop, eligible_dates, find_stop, missed_mondays


class CountError(OpenEvalError):
    """There is no window to count, or not on this date."""


@dataclass(frozen=True)
class GroupCounts:
    """The eligible matches of each group in the window, up to the stopping date if there is one."""

    side_out_doubles: int
    side_out_singles: int
    rally_doubles: int
    rally_singles: int


@dataclass(frozen=True)
class CountRun:
    """One weekly run. The hash names the export that the run read.

    eligible_in_window are the matches of side-out doubles, which alone set the stop. They are in
    eligible_by_group too, beside the groups that have no target.

    The fields can never change once a cycle has locked, because its locked code reads the
    counts that newer code wrote.
    """

    cycle: int
    run_at: datetime
    data_version: str
    matches_sha256: str
    rows_after_run_date: int
    eligible_in_window: int
    eligible_by_group: GroupCounts
    missed_mondays: tuple[date, ...]
    stop: Stop | None

    @property
    def run_date(self) -> date:
        return self.run_at.date()


def read_runs(records: Records, cycle: int) -> list[CountRun]:
    """The runs of a cycle so far, in order."""
    return [decode(CountRun, data) for data in records.counts(cycle)]


def run_count(data: Path, records: Path, clock: Clock = utc_now) -> CountRun:
    """Count the open window's eligible matches, and record the run.

    The first run that shows the end of the window sets the stopping date. Every
    later run carries it unchanged and counts the window up to it.
    """
    now = clock()
    today = session_date(now)
    store = open_records(records, data)
    cycles = store.locked_cycles()
    if not cycles and store.pending(1):
        raise CountError(
            "The lock of cycle 1 is unfinished: it was started and has no finished record. "
            "Run lock again, then count again."
        )
    if not cycles:
        raise CountError(f"no cycle is locked in {records}, so there is no window to count")
    lock = lock_in_force(store, cycles[-1])
    if today < lock.window_start:
        raise CountError(f"the window of cycle {lock.cycle} starts on {lock.window_start}")
    earlier = read_runs(store, lock.cycle)
    _check_order(earlier, lock.cycle, today)

    export = read_export(data)
    matches = parse_schedule(export.matches)
    kept = [match for match in matches if match.played_on <= today]
    cfg = _locked_config(store, lock)
    dates = eligible_dates(kept, cfg, lock.window_start)
    stop = earlier[-1].stop if earlier else None
    if stop is None:
        stop = find_stop(dates, lock.window_start, today, export.data_version)

    def in_window(days: Iterable[date]) -> int:
        return sum(stop is None or day <= stop.played_on for day in days)

    def of_group(group: Group) -> int:
        return in_window(eligible_dates(kept, cfg, lock.window_start, group))

    run = CountRun(
        cycle=lock.cycle,
        run_at=now.astimezone(UTC),
        data_version=export.data_version,
        matches_sha256=export.matches_sha256,
        rows_after_run_date=len(matches) - len(kept),
        eligible_in_window=in_window(dates),
        eligible_by_group=GroupCounts(
            side_out_doubles=in_window(dates),
            side_out_singles=of_group(SIDE_OUT_SINGLES),
            rally_doubles=of_group(RALLY_DOUBLES),
            rally_singles=of_group(RALLY_SINGLES),
        ),
        missed_mondays=tuple(
            missed_mondays(lock.lock_date, today, [run.run_date for run in earlier])
        ),
        stop=stop,
    )
    store.keep_export(export)
    store.write_count(lock.cycle, today, encode(run))
    return run


def _check_order(earlier: Sequence[CountRun], cycle: int, today: date) -> None:
    """One run a Monday, so that nobody can choose between two."""
    if not earlier or earlier[-1].run_date < today:
        return
    last = earlier[-1].run_date
    if last == today:
        raise ExistingRecordError(f"cycle {cycle} was already counted on {today}, and it stands")
    raise CountError(f"cycle {cycle} already has a later run, of {last}. Check this clock.")


def _locked_config(store: Records, lock: LockRecord) -> Config:
    """The parameter set that the cycle locked, which a later engine can lack or give anew."""
    name = lock.locked_release.parameter_set
    advice = (
        f"Count from a checkout of the tag cycle-{cycle_label(lock.cycle)}-lock. "
        "If the count is refused there too, the lock record is wrong, and open-eval relock "
        f"corrects it.{unfinished_hint(store, lock.cycle)}"
    )
    try:
        cfg = Config.published(name)
    except ConfigError:
        raise CountError(
            f"the installed engine has no parameter set {name}, which cycle {lock.cycle} locked. "
            f"{advice}"
        ) from None
    if cfg.parameter_fingerprint() != lock.locked_release.parameter_fingerprint:
        raise CountError(
            f"parameter set {name} of the installed engine is not the one that cycle "
            f"{lock.cycle} locked. {advice}"
        )
    return cfg


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "count",
        help=f"count the open window's matches, on a Monday before {CLOSING_HOUR}:00 UTC",
    )
    parser.add_argument("--data", type=Path, required=True, help="the folder with the export")
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    run = run_count(args.data, args.records)
    missed = ", ".join(str(day) for day in run.missed_mondays) or "none"
    say(f"cycle: {run.cycle}")
    say(f"data_version: {run.data_version}")
    say(f"eligible matches in the window: {run.eligible_in_window}")
    by_group = run.eligible_by_group
    say("eligible by group, of which only the first closes the window:")
    say(f"  {SIDE_OUT_DOUBLES.name}: {by_group.side_out_doubles}")
    say(f"  {SIDE_OUT_SINGLES.name}: {by_group.side_out_singles}")
    say(f"  {RALLY_DOUBLES.name}: {by_group.rally_doubles}")
    say(f"  {RALLY_SINGLES.name}: {by_group.rally_singles}")
    say(f"rows dated after today, left out: {run.rows_after_run_date}")
    say(f"missed Mondays: {missed}")
    say(f"stopping date: {_describe(run.stop)}")
    following = run.cycle + 1
    if open_records(args.records, args.data).pending(following):
        say(f"A lock of cycle {following} was started and may be unfinished. Run lock again.")
    if run.stop is not None and run.stop.set_on == run.run_date:
        say(f"Cycle {following} locks in this session, before {CLOSING_HOUR}:00 UTC.")
    elif run.stop is not None:
        say(f"Cycle {following} is late. Its lock needs --late-reason.")
    return 0


def _describe(stop: Stop | None) -> str:
    if stop is None:
        return "not reached"
    cause = f"{TARGET} reached" if stop.reached else "after 12 months"
    return (
        f"{stop.played_on} ({cause}), "
        f"set by the run of {stop.set_on} on data version {stop.data_version}"
    )
