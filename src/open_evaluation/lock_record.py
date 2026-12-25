# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a lock fixes (METHOD.md section 14), and the public lock.md made from it.

lock.md is rendered from the record alone. So the private record can be checked
against the public file at any time by rendering it again.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from .cycle_plan import REASON_TEXTS, Rule, StandardReason, cycle_label
from .window import TARGET, Stop

_LOCK_DATE = re.compile("^- Lock date L: ([0-9]{4}-[0-9]{2}-[0-9]{2})$", re.MULTILINE)


@dataclass(frozen=True)
class EngineLock:
    """An engine as a lock fixes it.

    A candidate in this repository has the package's version and source hash in
    place of a wheel, and runs on the locked release's engine.
    """

    kind: Literal["release", "engine", "parameters", "in_repository"]
    version: str
    wheel_sha256: str | None
    package_sha256: str | None
    installed_files_sha256: str
    parameter_set: str
    parameter_fingerprint: str


@dataclass(frozen=True)
class History:
    """The matches dated on or before the lock date, as they stood at the lock."""

    matches: int
    first: date
    last: date
    sha256: str


@dataclass(frozen=True)
class LockRecord:
    """Everything a lock fixes.

    matches_sha256 names the export that was read, and late_reason says why a lock is late.
    The public file shows neither. The cycle's report shows the reason. The fields can
    never change once a cycle has locked, because the locked code of the cycle before reads
    this record.
    """

    cycle: int
    rule: Rule
    standard_plan_reason: StandardReason | None
    commit: str
    locked_at: datetime
    lock_date: date
    window_start: date
    twelve_month_date: date
    method_sha256: str
    plan_sha256: str
    cycle_json_sha256: str
    release_json_sha256: str
    package_sha256: str
    locked_release: EngineLock
    candidate: EngineLock | None
    data_version: str
    matches_sha256: str
    history: History
    rows_after_lock_date: int
    previous: Stop | None
    late_reason: str | None


_KINDS = {
    "release": "engine release",
    "engine": "engine with its own wheel",
    "parameters": "the locked release with other parameter values",
    "in_repository": "code in this repository",
}


def lock_date_in(text: str) -> date:
    """The lock date in a lock.md. Raises ValueError when it has none."""
    found = _LOCK_DATE.search(text)
    if found is None:
        raise ValueError("no lock date")
    return date.fromisoformat(found[1])


def render_lock(record: LockRecord) -> str:
    """The text of lock.md: hashes, dates and counts only.

    No byte of it can change once a cycle has locked, because the locked code of the cycle
    before renders this text again and compares it.
    """
    label = cycle_label(record.cycle)
    parts = [
        f"# Lock of cycle {label}",
        "This file records what the lock fixed before the window opened (`METHOD.md`, "
        f"section 14). The tag `cycle-{label}-lock` identifies the lock.",
        *lock_sections(record),
    ]
    return "\n\n".join(parts) + "\n"


def lock_sections(record: LockRecord) -> list[str]:
    """The sections that show the record. The file of a correction ends with them too."""
    parts = [
        _cycle_part(record),
        _files_part(record, cycle_label(record.cycle)),
        _engines_part(record),
        _data_part(record),
    ]
    if record.previous is not None:
        parts.append(_previous_part(record.previous, record.lock_date))
    return parts


def _cycle_part(record: LockRecord) -> str:
    if record.standard_plan_reason is None:
        plan = "as merged"
    else:
        reason = REASON_TEXTS[record.standard_plan_reason]
        plan = f"the standard plan, because {reason}. This is a reported deviation."
    return "\n".join(
        (
            "## Cycle",
            "",
            f"- Rule: `{record.rule}`",
            f"- Plan: {plan}",
            f"- Commit that the hashes cover: `{record.commit}`",
            f"- Lock time: {record.locked_at:%Y-%m-%d %H:%M:%S} UTC",
            f"- Lock date L: {record.lock_date}",
            f"- Window start: {record.window_start}",
            f"- 12-month date: {record.twelve_month_date}",
        )
    )


def _files_part(record: LockRecord, label: str) -> str:
    rows = {
        "METHOD.md": record.method_sha256,
        f"cycles/{label}/plan.md": record.plan_sha256,
        f"cycles/{label}/cycle.json": record.cycle_json_sha256,
        "release.json": record.release_json_sha256,
        "src/open_evaluation/": record.package_sha256,
    }
    return "\n".join(
        (
            "## Files",
            "",
            "| File | sha256 |",
            "| --- | --- |",
            *(f"| `{name}` | `{digest}` |" for name, digest in rows.items()),
            "",
            "The hash of the package folder is the sha256 of the sorted lines that `sha256sum` "
            "prints for its files, with their paths from the top of the repository.",
        )
    )


def _engines_part(record: LockRecord) -> str:
    engines = {"Locked release": record.locked_release}
    if record.candidate is not None:
        engines["Candidate"] = record.candidate
    return "\n\n".join(("## Engines", *(_engine_table(name, one) for name, one in engines.items())))


def _engine_table(name: str, engine: EngineLock) -> str:
    rows = {
        "Kind": _KINDS[engine.kind],
        "Version": engine.version,
        "Wheel sha256": _code(engine.wheel_sha256),
        "Package source sha256": _code(engine.package_sha256),
        "Installed-files digest": _code(engine.installed_files_sha256),
        "Parameter set": engine.parameter_set,
        "Parameter fingerprint": _code(engine.parameter_fingerprint),
    }
    return "\n".join(
        (
            f"| {name} | |",
            "| --- | --- |",
            *(f"| {field} | {value} |" for field, value in rows.items() if value is not None),
        )
    )


def _code(value: str | None) -> str | None:
    return None if value is None else f"`{value}`"


def _data_part(record: LockRecord) -> str:
    history = record.history
    return "\n".join(
        (
            "## History at the lock",
            "",
            f"- Data version: `{record.data_version}`",
            f"- Matches: {history.matches}",
            f"- First date: {history.first}",
            f"- Last date: {history.last}",
            f"- History sha256: `{history.sha256}`",
            f"- Rows dated after L, left out: {record.rows_after_lock_date}",
        )
    )


def _previous_part(stop: Stop, lock_date: date) -> str:
    cause = (
        f"when the count reached {TARGET} eligible matches"
        if stop.reached
        else "12 months after the window started"
    )
    lines = [
        "## Previous cycle",
        "",
        f"- Stopping date: {stop.played_on}, {cause}",
        f"- Set by the run of {stop.set_on} on data version `{stop.data_version}`",
    ]
    if stop.set_on != lock_date:
        lines.append(
            f"- This lock was taken on {lock_date}, in a later session than that run. "
            "This is a reported deviation."
        )
    return "\n".join(lines)
