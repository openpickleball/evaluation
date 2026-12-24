# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read window_counts.json: the counts of chains that METHOD.md section 2 asks of an export.

The file belongs to one export and one window, and it says so itself. The counts
of another export or window are refused, because nothing in the counts would show it.
"""

from collections import Counter
from collections.abc import Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING, Literal

from . import OpenEvalError
from .typed_json import JsonError, load, read
from .withheld import WithheldMatch, chains_between

if TYPE_CHECKING:
    # The records take the file's name from here.
    from .records import Export

COUNTS_FILE = "window_counts.json"
FORMAT = 1
_EXPIRY_TIME = time(3, 30)  # UTC, when the backend's daily expiry job starts
_RUNS_LISTED = timedelta(hours=48)
_DAY = timedelta(days=1)

State = Literal[
    "held_duplicate",
    "pending",
    "disputed",
    "duplicate_voided",
    "dispute_expired",
    "moderator_voided",
    "organizer_voided",
    "voided_other",
]


class WindowCountsError(OpenEvalError):
    """The counts cannot be used for this export and window. The message names the field."""


class UnreadableCountsError(WindowCountsError):
    """The file has not the form that this version knows, so another version has to read it.

    exported_at is the time that it names, when at least that can be read.
    """

    def __init__(self, message: str, exported_at: datetime | None) -> None:
        super().__init__(message)
        self.exported_at = exported_at


@dataclass(frozen=True)
class UnconfirmedChains:
    """The chains that nobody ever confirmed, of one state, route and event."""

    state: State
    submitted_via: Literal["user", "app"]
    has_event: bool
    chains: int


@dataclass(frozen=True)
class DisputedChains:
    """The chains of one state that had a dispute and are not counted."""

    state: State
    chains: int


@dataclass(frozen=True)
class WithheldChains:
    """The chains of one state that withheld.csv lists."""

    state: State
    chains: int


@dataclass(frozen=True)
class WindowCounts:
    """The counts of an export for the window from window_start to stopping_date.

    withheld_window_chains is None when the file does not give them, and the only field
    that it can leave out. Those counts and a withheld_sha256 of null are for exports
    without withheld.csv, which METHOD.md does not allow yet.
    """

    format: int
    exported_at: datetime
    matches_sha256: str
    withheld_sha256: str | None
    window_start: date
    stopping_date: date
    unconfirmed_window_matches: tuple[UnconfirmedChains, ...]
    corrected_window_chains: int
    disputed_window_chains: tuple[DisputedChains, ...]
    expiry_runs: tuple[datetime, ...]
    overdue_window_matches: int
    withheld_window_chains: tuple[WithheldChains, ...] | None = None


def parse_window_counts(
    data: bytes, export: "Export", window_start: date, stop: date
) -> WindowCounts:
    """The counts in a window_counts.json with these bytes, which must be for this window.

    Raises UnreadableCountsError for a whole file of this export in a form that this version
    does not know, and WindowCountsError for one that has to be exported again.
    """
    try:
        found = load(data)
    except JsonError as error:
        raise WindowCountsError(f"{COUNTS_FILE}: {error}. Export all files again.") from None
    try:
        # Another format has other fields, so it is named before they are looked at.
        if found.get("format", FORMAT) != FORMAT:
            raise JsonError(f"format must be {FORMAT}")
        counts = read(WindowCounts, {"withheld_window_chains": None} | found)
    except JsonError as error:
        problem = _wrong_part(found, export, window_start, stop)
        if problem is not None:
            raise WindowCountsError(f"{COUNTS_FILE}: {error}, and {problem}") from None
        exported_at = _moment(found.get("exported_at"))
        raise UnreadableCountsError(f"{COUNTS_FILE}: {error}", exported_at) from None
    for problem in (
        _wrong_export(counts, export),
        _wrong_window(counts, window_start, stop),
        _wrong_count(counts),
        _wrong_run(counts),
    ):
        if problem is not None:
            raise WindowCountsError(f"{COUNTS_FILE}: {problem}")
    return counts


def check_disputed(counts: WindowCounts, withheld: Iterable[WithheldMatch]) -> None:
    """Refuse disputed chains that are neither withheld nor unconfirmed.

    METHOD.md section 2 has every one in one of the two, with the same state, and the
    report says so.
    """
    there: Counter[str] = Counter()
    there.update(chains_between(withheld, counts.window_start, counts.stopping_date))
    for row in counts.unconfirmed_window_matches:
        there[row.state] += row.chains
    for one in counts.disputed_window_chains:
        if one.chains > there[one.state]:
            raise WindowCountsError(
                f"{COUNTS_FILE}: disputed_window_chains has {one.chains} with the state "
                f"{one.state}, and only {there[one.state]} chains with that state are withheld "
                "or unconfirmed. Export all files again."
            )


def check_withheld(counts: WindowCounts, withheld: Iterable[WithheldMatch]) -> None:
    """Refuse counts of withheld chains that are not those of withheld.csv, state by state."""
    if counts.withheld_window_chains is None:
        return
    listed = Counter({one.state: one.chains for one in counts.withheld_window_chains})
    there = chains_between(withheld, counts.window_start, counts.stopping_date)
    for state in sorted(listed.keys() | there.keys()):
        if listed[state] != there[state]:
            raise WindowCountsError(
                f"{COUNTS_FILE}: withheld_window_chains has {listed[state]} with the state "
                f"{state}, and withheld.csv has {there[state]} in the window. Export all files "
                "again."
            )


def _wrong_part(
    found: Mapping[str, object], export: "Export", window_start: date, stop: date
) -> str | None:
    """What shows that a file in an unknown form is not for this export and window.

    Only a hash or a date that is there under its name can show that.
    """
    for name, expected in (
        ("matches_sha256", export.matches_sha256),
        ("withheld_sha256", export.withheld_sha256),
    ):
        if isinstance(found.get(name), str) and found[name] != expected:
            return f"{name} is not that of the file beside it. Export all files again."
    for name, day in (("window_start", window_start), ("stopping_date", stop)):
        moment = _moment(found.get(name))
        if moment is not None and moment.date() != day:
            return f"{name} must be {day}"
    return None


def _moment(value: object) -> datetime | None:
    """A time or a date in the file, when it has the usual form."""
    try:
        return datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _wrong_export(counts: WindowCounts, export: "Export") -> str | None:
    if counts.matches_sha256 != export.matches_sha256:
        return "matches_sha256 is not that of the matches.csv beside it. Export all files again."
    if counts.withheld_sha256 is None:
        return (
            "withheld_sha256 is null, and withheld.csv is required (METHOD.md, section 2). "
            "Export all files again with it."
        )
    if counts.withheld_sha256 != export.withheld_sha256:
        return "withheld_sha256 is not that of the withheld.csv beside it. Export all files again."
    return None


def _wrong_window(counts: WindowCounts, window_start: date, stop: date) -> str | None:
    if counts.window_start != window_start:
        return f"window_start must be {window_start}, and it is {counts.window_start}"
    if counts.stopping_date != stop:
        return f"stopping_date must be {stop}, and it is {counts.stopping_date}"
    return None


def _wrong_count(counts: WindowCounts) -> str | None:
    unconfirmed, disputed = counts.unconfirmed_window_matches, counts.disputed_window_chains
    withheld = counts.withheld_window_chains or ()
    combinations = [(row.state, row.submitted_via, row.has_event) for row in unconfirmed]
    for name, rows, keys in (
        ("unconfirmed_window_matches", unconfirmed, combinations),
        ("disputed_window_chains", disputed, [row.state for row in disputed]),
        ("withheld_window_chains", withheld, [row.state for row in withheld]),
    ):
        repeated = _first_repeated(keys)
        if repeated is not None:
            return f"{name}.{repeated} repeats a combination that is already listed"
        for number, row in enumerate(rows):
            if row.chains < 1:
                return f"{name}.{number}.chains must be 1 or more"
    for name in ("corrected_window_chains", "overdue_window_matches"):
        if getattr(counts, name) < 0:
            return f"{name} must be 0 or more"
    return None


def _wrong_run(counts: WindowCounts) -> str | None:
    for number, run in enumerate(counts.expiry_runs):
        if not timedelta(0) <= counts.exported_at - run <= _RUNS_LISTED:
            return f"expiry_runs.{number} must be in the 48 hours before exported_at"
    # Two times with different offsets can be the same moment, and compare equal.
    repeated = _first_repeated(counts.expiry_runs)
    return None if repeated is None else f"expiry_runs.{repeated} is listed twice"


def _first_repeated(values: Sequence[Hashable]) -> int | None:
    """The position of the first value that came before, or None."""
    seen: set[Hashable] = set()
    for number, value in enumerate(values):
        if value in seen:
            return number
        seen.add(value)
    return None


def missed_expiry_days(counts: WindowCounts) -> list[date]:
    """The UTC dates, of the last two that the export needed, on which the expiry job did not run.

    Those are the date of the last 03:30 UTC up to the export, and the date before it.
    """
    exported = counts.exported_at.astimezone(UTC)
    last = exported.date() if exported.time() >= _EXPIRY_TIME else exported.date() - _DAY
    runs = [run.astimezone(UTC) for run in counts.expiry_runs]
    covered = {run.date() for run in runs if run.time() >= _EXPIRY_TIME}
    return [day for day in (last - _DAY, last) if day not in covered]
