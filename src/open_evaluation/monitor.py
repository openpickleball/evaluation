# SPDX-License-Identifier: AGPL-3.0-or-later
"""Monitoring of the open window, from METHOD.md section 12.

It scores the locked release on the exports that the weekly counts kept. Everything it
finds stays in the private records folder. An alarm changes nothing by itself.
"""

import argparse
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from open_engine import Config, Match

from . import OpenEvalError
from .baselines import team_a_won
from .clock import Clock, utc_now
from .count import CountRun
from .cycle_plan import cycle_label
from .dataset import InputError, parse_matches
from .eligibility import eligible
from .engine_run import by_id
from .information import bin_rows
from .intervals import RESAMPLES
from .lock_correction import lock_in_force, unfinished_hint
from .lock_record import LockRecord
from .monitor_record import (
    BIAS,
    Checkpoint,
    MonitoredBin,
    MonitoredMetric,
    MonitorRun,
    alarm_goes_off,
    counts_to_monitor,
    due_checkpoints,
    read_monitoring,
)
from .output import say
from .predict import predict
from .records import ExistingRecordError, MissingExportError, Records, open_records
from .release import EngineMismatchError, check_installed
from .rows import engine_values, estimate, point_share
from .run_record import read_run_records
from .typed_json import encode

# Where score writes the report of a run, in the run's folder.
_REPORT = Path("report/report.md")


class MonitorError(OpenEvalError):
    """There is nothing that can be monitored, or a count cannot be."""


class UnreadableExportError(MonitorError):
    """This version cannot read an export, and newer code may."""


@dataclass(frozen=True)
class Monitored:
    """One count that was monitored now, and the file of its record."""

    run: MonitorRun
    path: Path


@dataclass(frozen=True)
class LeftAlone:
    """A cycle with counts that are not monitored any more, because its report is written."""

    cycle: int


def run_monitor(
    records: Path, *, clock: Clock = utc_now, resamples: int = RESAMPLES
) -> Iterator[Monitored | LeftAlone]:
    """Monitor every count that has no record yet, of every locked cycle, oldest first.

    It gives each step once it is done, so that the caller can tell of it even when a later
    one fails. A cycle that locked another engine than the installed one, or that has an
    export this version cannot read, is refused after the others are done. The clock only
    gives the time in the records.
    """
    store = open_records(records)
    cycles = store.locked_cycles()
    if not cycles and store.pending(1):
        raise MonitorError(
            "The lock of cycle 1 is unfinished: it was started and has no finished record. "
            "Run lock again, then count and monitor."
        )
    if not cycles:
        raise MonitorError(f"no cycle is locked in {records}, so there is no window to monitor")
    refusals: list[str] = []
    kind: type[OpenEvalError] = EngineMismatchError
    for cycle in cycles:
        if has_report(store, cycle):
            # That report has said which counts were monitored, so none is added now.
            if len(store.monitoring(cycle)) < len(counts_to_monitor(store, cycle)):
                yield LeftAlone(cycle)
            continue
        earlier = read_monitoring(store, cycle)
        waiting = counts_to_monitor(store, cycle)[len(earlier) :]
        if not waiting:
            continue
        lock = lock_in_force(store, cycle)
        try:
            cfg = check_installed(lock.locked_release)
        except EngineMismatchError as error:
            refusals.append(
                f"cycle {cycle} was not monitored, because {error}. Run monitor from a checkout "
                f"of the tag cycle-{cycle_label(cycle)}-lock after uv sync --locked. If it is "
                'refused there too, the lock record is wrong, and "Correcting a lock record" in '
                "cycles/README.md says what to do."
                f"{unfinished_hint(store, cycle)}"
            )
            continue
        looked = {one.matches for run in earlier for one in run.checkpoints}
        for count in waiting:
            try:
                run = _monitor(store, lock, cfg, count, looked, _utc(clock()), resamples)
            except UnreadableExportError as error:
                # The later counts of the cycle wait too, because this one can have a look.
                refusals.append(str(error))
                kind = UnreadableExportError
                break
            # A score can have written its report in the meantime.
            if has_report(store, cycle):
                yield LeftAlone(cycle)
                break
            try:
                path = store.write_monitoring(cycle, run.count_date, encode(run))
            except ExistingRecordError:
                raise ExistingRecordError(
                    f"another process monitored the count of {run.count_date} of cycle {cycle} "
                    "just now, and its record stands. Run monitor again."
                ) from None
            looked.update(one.matches for one in run.checkpoints)
            yield Monitored(run, path)
    if refusals:
        raise kind(" ".join(f"{one.rstrip('.')}." for one in refusals))


def has_report(store: Records, cycle: int) -> bool:
    """Whether a run of the score wrote its report. One that failed before that does not count."""
    return any(
        run.kind in ("locked", "deviation") and (store.run_folder(cycle, number) / _REPORT).exists()
        for number, run in read_run_records(store, cycle).items()
    )


def _utc(now: datetime) -> datetime:
    if now.utcoffset() is None:
        raise MonitorError("the clock gives no time zone")
    return now.astimezone(UTC)


def _monitor(
    store: Records,
    lock: LockRecord,
    cfg: Config,
    count: CountRun,
    looked: Collection[int],
    now: datetime,
    resamples: int,
) -> MonitorRun:
    """Score the locked release on the window as this count saw it."""
    day = count.run_date
    try:
        data = store.kept_matches(count.data_version, count.matches_sha256)
    except MissingExportError:
        data = None
    try:
        matches = None if data is None else [record.match for record in parse_matches(data)]
    except InputError as error:
        raise UnreadableExportError(
            f"this version cannot read the export of the count of {day} of cycle {lock.cycle}, so "
            f"nothing is recorded for it, and newer code can monitor it later: {error}. If the "
            "export itself is wrong, so that no newer code will read it, move the folder "
            f"{store.export_folder(count.data_version)} out of the exports folder and keep it, "
            "and leave an empty folder with its name there. "
            "Then run monitor, which records that this export was not kept and goes on, and "
            "move the folder back at once in place of the empty one, before any note or relock and "
            "before the next lock or score, because each of them can need it. That record is final"
        ) from None
    metrics: tuple[MonitoredMetric, ...] = ()
    reliability: tuple[MonitoredBin, ...] = ()
    shares: tuple[MonitoredBin, ...] = ()
    looks: tuple[Checkpoint, ...] = ()
    scored: list[Match] = []
    if matches is not None:
        cut = day if count.stop is None else min(day, count.stop.played_on)
        ledger = [match for match in matches if match.played_on <= cut]
        predictions = by_id(predict(ledger, cfg))
        scored = [
            match
            for match in eligible(ledger, cfg)
            if match.played_on >= lock.window_start and match.match_id in predictions
        ]
    if scored:
        values = engine_values(scored, predictions)
        found = [predictions[match.match_id] for match in scored]
        metrics = tuple(_metric(name, scored, one, resamples) for name, one in values.items())
        reliability = _table(
            scored,
            [one.win_probability for one in found],
            [float(team_a_won(match)) for match in scored],
            resamples,
        )
        shares = _table(
            scored,
            [one.expected for one in found],
            [point_share(match) for match in scored],
            resamples,
        )
        looks = tuple(
            _look(scored[:size], values[BIAS][:size], resamples)
            for size in due_checkpoints(len(scored), looked)
        )
    return MonitorRun(
        cycle=lock.cycle,
        count_date=day,
        monitored_at=now,
        data_version=count.data_version,
        matches_sha256=count.matches_sha256,
        export_kept=matches is not None,
        scored_matches=None if matches is None else len(scored),
        metrics=metrics,
        reliability=reliability,
        point_share=shares,
        checkpoints=looks,
    )


def _metric(
    name: str, matches: Sequence[Match], values: Sequence[float], resamples: int
) -> MonitoredMetric:
    # The records of monitoring are private, so they have the interval from 4 dates on.
    found = estimate(matches, values, resamples, private=True)
    low, high = (None, None) if found.two_way is None else (found.two_way.low, found.two_way.high)
    return MonitoredMetric(name, found.value, low, high)


def _look(matches: Sequence[Match], biases: Sequence[float], resamples: int) -> Checkpoint:
    """One look on the matches of a checkpoint, which has no alarm without an interval."""
    bias = _metric(BIAS, matches, biases, resamples)
    alarm = alarm_goes_off(bias.value, bias.low, bias.high)
    return Checkpoint(len(matches), bias.value, bias.low, bias.high, alarm)


def _table(
    matches: Sequence[Match],
    predicted: Sequence[float],
    observed: Sequence[float],
    resamples: int,
) -> tuple[MonitoredBin, ...]:
    return tuple(
        MonitoredBin(
            lower=row.bin.lower,
            predicted=row.bin.predicted,
            observed=row.bin.observed,
            count=row.bin.count,
            low=None if row.interval is None else row.interval.low,
            high=None if row.interval is None else row.interval.high,
        )
        for row in bin_rows(matches, predicted, observed, resamples, private=True)
    )


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "monitor", help="score the locked release on the open window, for the private records only"
    )
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    done = 0
    for step in run_monitor(args.records):
        if isinstance(step, LeftAlone):
            say(
                f"cycle {step.cycle} is left alone: a score run has written its report, which "
                "says what was monitored"
            )
            continue
        done += 1
        _tell(step)
    if not done:
        say("nothing is left to monitor")
    return 0


def _tell(step: Monitored) -> None:
    """Say what was done, with no number of the window: its interim results stay private."""
    run = step.run
    name = f"cycle {run.cycle}, count of {run.count_date}"
    if not run.export_kept:
        say(f"{name}: its export is not kept any more, so nothing was computed")
    else:
        say(f"{name}: monitored")
        if not run.checkpoints:
            say("checkpoints: none looked at")
    for look in run.checkpoints:
        say(f"checkpoint {look.matches}: {_outcome(look)}")
    say(f"record: {step.path}")
    alarms = [look.matches for look in run.checkpoints if look.alarm]
    if alarms:
        say("An alarm means investigate. It changes nothing for the open window.")
    for matches in alarms:
        say(
            f"Then record the finding: open-eval note --records DIR --repo DIR --cycle {run.cycle} "
            f"--about alarm --checkpoint {matches} --text TEXT"
        )


def _outcome(look: Checkpoint) -> str:
    if look.low is None:
        return "its matches give no interval, so there is no alarm"
    return "the alarm went off" if look.alarm else "no alarm"
