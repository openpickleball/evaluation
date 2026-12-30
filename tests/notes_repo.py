# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the tests of a report put into the records: counts, monitoring records and notes.

Every number of a monitoring record here is invented, and looks like no other number.
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime

from conftest import csv_bytes
from lock_repo import at
from open_evaluation.count import CountRun, GroupCounts, read_runs
from open_evaluation.monitor_record import (
    Checkpoint,
    MonitoredBin,
    MonitoredMetric,
    MonitorRun,
    read_monitoring,
)
from open_evaluation.notes import Note, read_notes
from open_evaluation.records import Export
from open_evaluation.typed_json import encode
from score_repo import CANCELLED, HISTORY, SECOND_LOCK, WINDOW, ScorePlace

EARLY = date(2027, 3, 8)
LAST = SECOND_LOCK
OFF = Checkpoint(100, -0.061973, -0.121973, -0.031973, True)
QUIET = Checkpoint(200, -0.041379, -0.131379, 0.021379, False)
QUIET_TOO = Checkpoint(300, 0.018391, -0.027391, 0.057391, False)


def monitor_run(count: CountRun, *looks: Checkpoint, scored: int = 4177) -> MonitorRun:
    """A record of this count with numbers that no report has."""
    return MonitorRun(
        cycle=count.cycle,
        count_date=count.run_date,
        monitored_at=datetime(2027, 4, 2, 5, 17, 23, 654321, tzinfo=UTC),
        data_version=count.data_version,
        matches_sha256=count.matches_sha256,
        export_kept=True,
        scored_matches=scored,
        metrics=(
            MonitoredMetric("brier", 0.217931, 0.187931, 0.247931),
            MonitoredMetric("log_loss", 0.617933, 0.587933, 0.647933),
            MonitoredMetric("accuracy", 0.637937, 0.577937, 0.697937),
            MonitoredMetric("share_mse", 0.213939, 0.181939, 0.245939),
            MonitoredMetric("share_mae", 0.097943, 0.087943, 0.107943),
            MonitoredMetric("favourite_bias", -0.012949, -0.052949, 0.032949),
        ),
        reliability=(MonitoredBin(0.5, 0.557951, 0.587951, scored, 0.527951, 0.627951),),
        point_share=(
            MonitoredBin(0.4, 0.451963, 0.411963, 19, 0.367959, 0.507959),
            MonitoredBin(0.5, 0.537961, 0.547961, scored - 19, 0.517961, 0.567961),
        ),
        checkpoints=looks,
    )


def add_early_count(place: ScorePlace, day: date = EARLY, matches: int = 4) -> CountRun:
    """A count before the last one of cycle 1, on an export of its own."""
    export = Export(csv_bytes(*HISTORY, CANCELLED, *WINDOW[:matches]), None)
    run = CountRun(
        cycle=1,
        run_at=at(day, hour=8),
        data_version=export.data_version,
        matches_sha256=export.matches_sha256,
        rows_after_run_date=0,
        eligible_in_window=matches,
        eligible_by_group=GroupCounts(matches, 0, 0, 0),
        missed_mondays=(),
        stop=None,
    )
    place.store.keep_export(export)
    place.store.write_count(1, day, encode(run))
    return run


def miss_mondays(place: ScorePlace, *days: date) -> None:
    """Have the last count of cycle 1 say that these Mondays had none."""
    run = read_runs(place.store, 1)[-1]
    path = place.records / f"counts/cycle-01/{run.run_date}.json"
    path.write_bytes(encode(replace(run, missed_mondays=days)))


def monitor(
    place: ScorePlace, *looks: Checkpoint, scored: int | None = None, cycle: int = 1
) -> None:
    """Record the monitoring of the first count that has none yet.

    Without scored, the count has a number of matches that reaches just these looks.
    """
    waiting = read_runs(place.store, cycle)[len(read_monitoring(place.store, cycle)) :]
    size = (47, 173, 271, 4177)[len(looks)] if scored is None else scored
    run = monitor_run(waiting[0], *looks, scored=size)
    place.store.write_monitoring(cycle, run.count_date, encode(run))


def monitor_gone(place: ScorePlace) -> None:
    """Record, for the first count that has no record, that its export was not kept."""
    waiting = read_runs(place.store, 1)[len(read_monitoring(place.store, 1)) :]
    run = replace(
        monitor_run(waiting[0]),
        export_kept=False,
        scored_matches=None,
        metrics=(),
        reliability=(),
        point_share=(),
    )
    place.store.write_monitoring(1, run.count_date, encode(run))


def note(
    place: ScorePlace,
    about: str,
    text: str,
    *,
    dates: Sequence[date] = (),
    checkpoint: int | None = None,
    cycle: int = 1,
) -> None:
    """Keep a note as open-eval note does, with none of its checks but the reader's."""
    record = Note(
        cycle=cycle,
        noted_at=datetime(2027, 4, 1, 12, tzinfo=UTC),
        about=about,
        dates=tuple(dates),
        checkpoint=checkpoint,
        text=text,
    )
    place.store.add_note(cycle, encode(record))
    read_notes(place.store, cycle)


def deviations_part(text: str) -> str:
    """The part on deviations of a report, with its parts on monitoring and on other runs."""
    return text.split("\n## Deviations\n")[1].split("\n## ")[0]


def items(text: str) -> list[str]:
    """The items of every list in this text."""
    return [line.removeprefix("- ") for line in text.splitlines() if line.startswith("- ")]
