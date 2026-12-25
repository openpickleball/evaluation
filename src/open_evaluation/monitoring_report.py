# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a report says of the monitoring of its window (METHOD.md section 12).

The scores of an open window stay private. So the report is written from Monitoring, which
has only what may be public, and it never gets a monitoring record.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from .count import CountRun
from .cycle_plan import cycle_label
from .monitor_record import CHECKPOINTS, MonitorRun
from .notes import Note, alarm_finding
from .report_text import bullets, code, escape_outside, heading, paragraph


@dataclass(frozen=True)
class Look:
    """One look at a checkpoint. finding is what the investigation of its alarm found.

    It is text from outside, and None without an alarm or without a note on it.
    """

    checkpoint: int
    count_date: date
    alarm: bool
    finding: str | None = None


@dataclass(frozen=True)
class Monitoring:
    """All that the public may know of the monitoring of one window, by the dates of the counts.

    A field here can reach the report. None may ever hold a number that monitoring computed,
    or say why a count was not monitored.
    """

    monitored: tuple[date, ...] = ()
    not_monitored: tuple[date, ...] = ()
    looks: tuple[Look, ...] = ()


def summarize(
    counts: Sequence[CountRun], runs: Sequence[MonitorRun], notes: Sequence[Note]
) -> Monitoring:
    """What may be public of these records. counts are those that had to be monitored."""
    monitored = tuple(run.count_date for run in runs if run.export_kept)
    return Monitoring(
        monitored=monitored,
        not_monitored=tuple(one.run_date for one in counts if one.run_date not in monitored),
        looks=tuple(
            Look(
                checkpoint=look.matches,
                count_date=run.count_date,
                alarm=look.alarm,
                finding=alarm_finding(notes, look.matches) if look.alarm else None,
            )
            for run in runs
            for look in run.checkpoints
        ),
    )


def monitoring_blocks(found: Monitoring) -> list[str]:
    """The part of the report. It has a list only when there is an alarm or a count is missing."""
    blocks = [
        heading(3, "Monitoring of the open window"),
        paragraph(
            "At each weekly count of an open window, the locked release is scored on the matches "
            f"so far ({code('METHOD.md')}, section 12). These interim scores stay private. So this "
            "part only says what was monitored and whether an alarm went off."
        ),
    ]
    if found.monitored:
        blocks += [
            paragraph(f"Counts that were monitored: {_dates(found.monitored)}."),
            paragraph(
                f"The alarm is checked once at each of {_and(CHECKPOINTS)} scored matches.",
                *_checked(found.looks),
            ),
        ]
    elif found.not_monitored:
        blocks.append(paragraph("No count of this cycle was monitored, so no alarm was checked."))
    else:
        blocks.append(
            paragraph("No weekly count of this cycle is recorded, so nothing was monitored.")
        )
    items = [_alarm(look) for look in found.looks if look.alarm]
    if found.not_monitored:
        items.append(f"Counts that were not monitored: {_dates(found.not_monitored)}")
    return [*blocks, bullets(items)] if items else blocks


def ended_monitoring_blocks(found: Mapping[int, Monitoring | None]) -> list[str]:
    """The alarms of the cycles that ended without a result, by cycle.

    No report of their own gives them. None stands for records that cannot be read.
    """
    items = [
        f"Cycle {cycle_label(cycle)}: {said}"
        for cycle, one in found.items()
        for said in _of_ended(one)
    ]
    if not items:
        return []
    title = heading(3, "Monitoring of cycles that ended without a result")
    return [title, bullets(items)]


def _of_ended(found: Monitoring | None) -> list[str]:
    if found is None:
        return ["Its monitoring records cannot be read, so an alarm can be missing here"]
    if not found.monitored:
        return ["No count was monitored, so no alarm was checked"]
    alarms = [_alarm(look) for look in found.looks if look.alarm]
    return alarms or ["No alarm went off at a count that was monitored"]


def _checked(looks: Sequence[Look]) -> list[str]:
    if not looks:
        return ["None of these was reached at a monitored count."]
    places = _and(f"{one.checkpoint} (the count of {one.count_date})" for one in looks)
    checked = f"It was checked at {places}."
    alarms = [look.checkpoint for look in looks if look.alarm]
    if not alarms:
        return [checked, "No alarm went off."]
    return [
        checked,
        f"The alarm went off at {_and(alarms)}.",
        "An alarm means investigate. It ships nothing, closes no window early and changes no rule.",
    ]


def _alarm(look: Look) -> str:
    start = f"The alarm at {look.checkpoint} scored matches, at the count of {look.count_date}."
    if look.finding is None:
        return f"{start} No finding is recorded"
    return f"{start} What the investigation found: {escape_outside(look.finding)}"


def _dates(days: Iterable[date]) -> str:
    return ", ".join(map(str, days))


def _and(values: Iterable[object]) -> str:
    """The values in words: a, b and c."""
    *most, last = map(str, values)
    return f"{', '.join(most)} and {last}" if most else last
