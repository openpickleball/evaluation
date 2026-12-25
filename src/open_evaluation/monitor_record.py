# SPDX-License-Identifier: AGPL-3.0-or-later
"""The private records of monitoring, and the rule of the alarm (METHOD.md section 12)."""

import contextlib
import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import NoReturn

from .count import CountRun
from .cycle_plan import cycle_label
from .metrics import PROBABILITY_CLIP
from .records import Records, RecordsError
from .rows import SHARE_METRICS, WIN_METRICS
from .typed_json import JsonError, decode

CHECKPOINTS = (100, 200, 300)
BIAS = "favourite_bias"
_METRICS = (*WIN_METRICS, *SHARE_METRICS)
_ALARM_BIAS = 0.03
# The least and the largest value that each metric can have for a match, and so for a mean.
# The log loss has a largest one because probabilities are clipped.
_RANGES: Mapping[str, tuple[float, float]] = {
    "brier": (0, 1),
    "log_loss": (0, -math.log(PROBABILITY_CLIP)),
    "accuracy": (0, 1),
    "share_mse": (0, 1),
    "share_mae": (0, 1),
    BIAS: (-1, 1),
}
_ROUNDING = 1e-9  # a mean can round to just outside the range of its values
_BIN_WIDTH = 0.1
_BIN_STARTS = tuple(index / 10 for index in range(10))


class MonitoringRecordError(RecordsError):
    """The monitoring records of a cycle are not ones that monitoring can have made."""


@dataclass(frozen=True)
class Checkpoint:
    """One look at the bias, on the window's first matches scored matches.

    low and high are None when the matches give no interval.
    """

    matches: int
    estimate: float
    low: float | None
    high: float | None
    alarm: bool


@dataclass(frozen=True)
class MonitoredMetric:
    """A metric of section 5 with its two-way interval, or None twice when there is none."""

    name: str
    value: float
    low: float | None
    high: float | None


@dataclass(frozen=True)
class MonitoredBin:
    """A bin of a table, with the date interval of its observed mean or None twice."""

    lower: float
    predicted: float
    observed: float
    count: int
    low: float | None
    high: float | None


@dataclass(frozen=True)
class MonitorRun:
    """What monitoring found at one weekly count, whose export the hashes name.

    When the export is not kept any more, scored_matches is None and nothing is computed.
    The fields can never change once a cycle has locked, because its locked code reads the
    records that newer code wrote.
    """

    cycle: int
    count_date: date
    monitored_at: datetime
    data_version: str
    matches_sha256: str
    export_kept: bool
    scored_matches: int | None
    metrics: tuple[MonitoredMetric, ...]
    reliability: tuple[MonitoredBin, ...]
    point_share: tuple[MonitoredBin, ...]
    checkpoints: tuple[Checkpoint, ...]


def alarm_goes_off(estimate: float, low: float | None, high: float | None) -> bool:
    """Whether the interval excludes 0 and the estimate is outside +/-0.03, both strictly.

    The numbers must not be rounded.
    """
    if low is None or high is None:
        return False
    return (low > 0 or high < 0) and abs(estimate) > _ALARM_BIAS


def due_checkpoints(scored: int, looked: Collection[int]) -> tuple[int, ...]:
    """The checkpoints that a scored set of this size reaches and no earlier count looked at."""
    return tuple(one for one in CHECKPOINTS if one <= scored and one not in looked)


def counts_to_monitor(store: Records, cycle: int) -> tuple[CountRun, ...]:
    """The counts of a cycle through the first one with a stop, because it closed the window."""
    found: list[CountRun] = []
    for number, data in enumerate(store.counts(cycle), start=1):
        try:
            run = decode(CountRun, data)
        except JsonError as error:
            raise MonitoringRecordError(
                f"count record {number} of cycle {cycle}, by date, in "
                f"{store.root / 'counts' / f'cycle-{cycle_label(cycle)}'}: {error}"
            ) from None
        if run.cycle != cycle or (found and run.run_date <= found[-1].run_date):
            raise MonitoringRecordError(
                f"the count records of cycle {cycle} in {store.root} do not fit together"
            )
        found.append(run)
        if run.stop is not None:
            break
    return tuple(found)


@dataclass(frozen=True)
class CountUses:
    """What the counts of a cycle need their exports for, once the next count is there.

    lasting has the data version of each export that the cycle uses like that of its lock,
    with the reason. waiting are the counts that monitoring still has to handle.
    """

    lasting: tuple[tuple[str, str], ...]
    waiting: tuple[CountRun, ...]


def uses_of_counts(store: Records, cycle: int, *, monitored_later: bool) -> CountUses:
    """The uses that METHOD.md section 14 names: a stopping date, and a checkpoint.

    When the records cannot show whether a count was one of the two, its export is taken for
    a used one. monitored_later is False when monitoring leaves the cycle alone.
    """
    # Before the counts, as in read_monitoring.
    records = store.monitoring(cycle)
    counts = {count.run_date: count for count in counts_to_monitor(store, cycle)}
    lasting: list[tuple[str, str]] = []
    waiting: list[CountRun] = []
    stop = counts[max(counts)].stop if counts else None
    if stop is not None:
        why = f"the count of {stop.set_on} set its stopping date"
        lasting.append((stop.data_version, why))
    runs: dict[date, MonitorRun] = {}
    for day, data in records.items():
        with contextlib.suppress(JsonError):
            runs[day] = decode(MonitorRun, data)
    for day, run in runs.items():
        looks = [str(look.matches) for look in run.checkpoints]
        if looks:
            were = "checkpoint" if len(looks) == 1 else "checkpoints"
            verb = "was" if len(looks) == 1 else "were"
            why = f"{were} {' and '.join(looks)} {verb} reached at the count of {day}"
            lasting.append((run.data_version, why))
    looked: set[int] = set()
    for day in sorted(counts.keys() | records.keys()):
        count, run = counts.get(day), runs.get(day)
        if count is None and run is None:
            raise MonitoringRecordError(
                f"the monitoring record of {day} of cycle {cycle} in {store.root} cannot be read, "
                "and no record of its count is there, so nothing says which export it was"
            )
        if (
            count is not None
            and day not in records
            and monitored_later
            and day > max(records, default=date.min)
        ):
            waiting.append(count)
        elif count is None or not _shows(run, count, looked):
            did = "reached a checkpoint"
            if count is None:
                did = f"set the stopping date or {did}"
            why = f"no record shows whether the count of {day} {did}"
            named = {one.data_version for one in (count, run) if one is not None}
            # A look is a use already.
            known = {run.data_version} if run is not None and run.checkpoints else set()
            lasting.extend((version, why) for version in sorted(named - known))
        if run is not None:
            looked.update(look.matches for look in run.checkpoints)
    return CountUses(tuple(lasting), tuple(waiting))


def _shows(run: MonitorRun | None, count: CountRun, looked: Collection[int]) -> bool:
    """Whether this record says which checkpoints monitoring reached at the count."""
    if run is None or not run.export_kept:
        return False
    try:
        _check(run, count, looked)
    except MonitoringRecordError:
        return False
    return True


def read_monitoring(store: Records, cycle: int) -> tuple[MonitorRun, ...]:
    """The monitoring records of a cycle, in order, each one checked."""
    # Before the counts, so that a count and its record that come in between stop nothing.
    kept = store.monitoring(cycle)
    counts = counts_to_monitor(store, cycle)
    found: list[MonitorRun] = []
    looked: set[int] = set()
    for place, (day, data) in enumerate(kept.items()):
        try:
            if place >= len(counts) or counts[place].run_date != day:
                _refuse("it is not of the first count that had no record yet")
            run = decode(MonitorRun, data)
            _check(run, counts[place], looked)
        except (JsonError, MonitoringRecordError) as error:
            raise MonitoringRecordError(
                f"the monitoring record of {day} of cycle {cycle} in {store.root}: {error}"
            ) from None
        looked.update(one.matches for one in run.checkpoints)
        found.append(run)
    return tuple(found)


def _refuse(problem: str) -> NoReturn:
    raise MonitoringRecordError(problem)


def _check(run: MonitorRun, count: CountRun, looked: Collection[int]) -> None:
    """Refuse a record that monitoring of this count cannot have made."""
    expected = {
        "cycle": count.cycle,
        "count_date": count.run_date,
        "data_version": count.data_version,
        "matches_sha256": count.matches_sha256,
    }
    for name, value in expected.items():
        if getattr(run, name) != value:
            _refuse(f"its {name} is not that of the count")
    if run.monitored_at.utcoffset() != timedelta(0):
        _refuse("monitored_at is not in UTC")
    if run.export_kept != (run.scored_matches is not None):
        _refuse("it must have scored_matches when the export is kept, and only then")
    scored = run.scored_matches or 0
    if scored < 0:
        _refuse("scored_matches is below 0")
    if tuple(one.name for one in run.metrics) != (_METRICS if scored else ()):
        _refuse("metrics does not hold the metrics of section 5")
    for name, table in {"reliability": run.reliability, "point_share": run.point_share}.items():
        _check_table(name, table, scored)
    if tuple(one.matches for one in run.checkpoints) != due_checkpoints(scored, looked):
        _refuse("checkpoints does not hold each one that is reached here for the first time")
    for part in (*run.metrics, *run.reliability, *run.point_share, *run.checkpoints):
        if (part.low is None) != (part.high is None):
            _refuse("an interval has only one end")
        if part.low is not None and part.high is not None and part.low > part.high:
            _refuse("an interval ends before it starts")
    # All metrics are over the same matches, so all have an interval or none has. The first
    # matches can be of one date while later ones are not, so a look can lack one alone.
    if len({one.low is None for one in run.metrics}) > 1:
        _refuse("some metrics have an interval and some have none")
    if any(one.low is None for one in run.metrics) and any(
        look.low is not None for look in run.checkpoints
    ):
        _refuse("a checkpoint has an interval and the metrics have none")
    # Only the values: the weights of a resample are additive, so an interval can reach further.
    for metric in run.metrics:
        _check_range(metric.name, metric.value)
    for look in run.checkpoints:
        _check_range(BIAS, look.estimate)
        if look.alarm != alarm_goes_off(look.estimate, look.low, look.high):
            _refuse(f"the alarm of checkpoint {look.matches} is not what its numbers give")


def _check_range(name: str, value: float) -> None:
    least, largest = _RANGES[name]
    if not least - _ROUNDING <= value <= largest + _ROUNDING:
        _refuse(f"a value of {name} is outside what it can be")


def _check_table(name: str, table: Sequence[MonitoredBin], scored: int) -> None:
    starts = [one.lower for one in table]
    if starts != sorted(set(starts)) or not set(starts) <= set(_BIN_STARTS):
        _refuse(f"{name} must hold bins 0.1 wide, each once and in order")
    if any(one.count < 1 for one in table) or sum(one.count for one in table) != scored:
        _refuse(f"the counts in {name} do not add up to scored_matches")
    if not all(0 <= value <= 1 for one in table for value in (one.predicted, one.observed)):
        _refuse(f"{name} holds a share that is not from 0 to 1")
    if not all(
        one.lower - _ROUNDING <= one.predicted <= one.lower + _BIN_WIDTH + _ROUNDING
        for one in table
    ):
        _refuse(f"{name} has a predicted mean that is outside its bin")
