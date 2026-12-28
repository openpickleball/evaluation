# SPDX-License-Identifier: AGPL-3.0-or-later
"""Score runs over several cycles with breaks that a test chooses. All matches are invented."""

import csv
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from open_engine import Config, Match

from conftest import match_id
from lock_repo import FakeClock, at
from open_evaluation import breaks
from open_evaluation.break_totals import BREAKS_FILE
from open_evaluation.export_day import export_time
from open_evaluation.score import Scored
from open_evaluation.window import Stop
from score_repo import (
    AFTER,
    HISTORY,
    LATER,
    SECOND_LOCK,
    SECOND_STOP,
    THIRD_LOCK,
    WINDOW,
    ScorePlace,
    _days,
    _doubles,
    add_third_lock,
)

THIRD_STOP, FOURTH_LOCK = date(2027, 4, 9), date(2027, 4, 12)
MUCH_LATER = export_time(THIRD_STOP, FOURTH_LOCK)
# With AFTER, the matches of the second window.
MORE = [_doubles(600 + n, SECOND_LOCK + timedelta(days=1 + n % 10), 4 * (n % 2)) for n in range(20)]
THIRD_WINDOW = [
    *_days(THIRD_LOCK + timedelta(days=1), THIRD_STOP, 701),
    *(_doubles(800 + n, THIRD_LOCK + timedelta(days=1 + n % 10), 4 * (n % 2)) for n in range(20)),
]


def add_second_window(place: ScorePlace) -> None:
    """The second cycle can be scored, with 20 matches more than add_third_lock gives it."""
    add_third_lock(place)
    place.write_export(
        (*HISTORY, *WINDOW, *AFTER, *MORE),
        window=(SECOND_LOCK + timedelta(days=1), SECOND_STOP),
        exported_at=LATER,
    )


def add_third_window(place: ScorePlace) -> None:
    """The third cycle can be scored, once the second one has its result."""
    place.to_main()
    rows = (*HISTORY, *WINDOW, *AFTER, *MORE, *THIRD_WINDOW)
    place.write_data(*rows)
    place.write_run(FOURTH_LOCK, Stop(THIRD_STOP, True, FOURTH_LOCK, "c" * 12), cycle=3)
    place.lock(4, FakeClock(at(FOURTH_LOCK)))
    window = (THIRD_LOCK + timedelta(days=1), THIRD_STOP)
    place.write_export(rows, window=window, exported_at=MUCH_LATER)
    place.to_tag(3)


def first_only_deviates(place: ScorePlace) -> Callable[[], None]:
    """Cycle 1 has a report of a deviation alone, so the next cycle can be scored before it.

    What this returns puts its export back, so that it can have its result after all.
    """
    place.fail_locked()
    files = {path: path.read_bytes() for path in place.data.iterdir() if path.is_file()}
    place.merge({"cycles/01/deviation-1/report.md": "Evidence.\n"}, pull=False)

    def back() -> None:
        for path, data in files.items():
            path.write_bytes(data)
        place.to_tag(1)

    return back


def scored_at(place: ScorePlace, cycle: int, now: datetime) -> Scored:
    scored = place.score(cycle, clock=FakeClock(now))
    assert isinstance(scored, Scored)
    return scored


def kept(place: ScorePlace, cycle: int = 1) -> Path:
    """The private record of the last locked run of a cycle."""
    runs = place.runs(cycle).items()
    number = max(number for number, run in runs if run.kind == "locked")
    return place.store.run_folder(cycle, number) / BREAKS_FILE


def report_of(place: ScorePlace, scored: Scored, cycle: int = 2) -> str:
    return " ".join(place.report(scored.commit, folder=f"cycles/{cycle:02d}").split())


def totals_of(place: ScorePlace, scored: Scored, cycle: int = 2) -> list[dict[str, str]]:
    """The lines of the totals in information.csv."""
    text = place.report(scored.commit, "information.csv", f"cycles/{cycle:02d}")
    return [row for row in csv.DictReader(text.splitlines()) if row["table"] == "break_total"]


def counts_of(place: ScorePlace, scored: Scored, cycle: int = 2) -> dict[str, tuple[int, int]]:
    """The matches in each total and those that wait, for each group that has any."""
    found = {
        (row["group"], row["measure"]): int(row["count"]) for row in totals_of(place, scored, cycle)
    }
    both = {
        group: (many, found[group, "waiting"])
        for (group, measure), many in found.items()
        if measure == "brier"
    }
    return {group: one for group, one in both.items() if any(one)}


def choose_breaks(monkeypatch: pytest.MonkeyPatch, weeks: Iterable[int]) -> None:
    """The matches of these numbers have a longest break of 10 days, and all others of 1."""
    chosen = frozenset(map(match_id, weeks))

    def found(ledger: Sequence[Match], cfg: Config) -> Iterator[tuple[Match, int | None]]:
        return ((match, 10 if match.match_id in chosen else 1) for match in ledger)

    monkeypatch.setattr(breaks, "with_longest_break", found)
