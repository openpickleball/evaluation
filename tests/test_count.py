# SPDX-License-Identifier: AGPL-3.0-or-later
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from conftest import csv_bytes, match_row, player
from open_evaluation import count
from open_evaluation.cli import main
from open_evaluation.clock import SessionError
from open_evaluation.count import CountError, CountRun, GroupCounts, read_runs, run_count
from open_evaluation.dataset import InputError
from open_evaluation.records import ExistingRecordError, Records, read_export
from open_evaluation.typed_json import decode, encode
from open_evaluation.window import Stop
from test_lock_record import FIRST

LOCK = FIRST.lock_date
START = FIRST.window_start
COMMIT = "a" * 40


def at(day: date, hour: int = 9) -> Callable[[], datetime]:
    return lambda: datetime(day.year, day.month, day.day, hour, 30, tzinfo=UTC)


def week(number: int) -> date:
    """The Monday some weeks after the lock."""
    return LOCK + timedelta(weeks=number)


def rows(window_days: list[int], **changes: str) -> list[dict[str, str]]:
    """Five matches that give the players their burn-in, then one on each day of the window."""
    history = [LOCK - timedelta(days=9)] * 5
    days = [*history, *(START + timedelta(days=day) for day in window_days)]
    return [
        match_row(number, played_on=day.isoformat(), sequence=str(number), **changes)
        for number, day in enumerate(days, start=1)
    ]


@pytest.fixture
def data(tmp_path: Path) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    return folder


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A records folder in which cycle 1 is locked."""
    records = Records(tmp_path / "records")
    records.write_pending(1, COMMIT, encode(FIRST), b"history")
    records.finish(1, COMMIT)
    return records.root


@pytest.fixture
def run(data: Path, folder: Path) -> Callable[..., CountRun]:
    """Count an export with matches on these days of the window, on a Monday after the lock."""

    def count_on(monday: date, window_days: list[int], **changes: str) -> CountRun:
        (data / "matches.csv").write_bytes(csv_bytes(*rows(window_days, **changes)))
        return run_count(data, folder, at(monday))

    return count_on


def test_a_run_counts_the_window_and_is_recorded(
    run: Callable[..., CountRun], data: Path, folder: Path
) -> None:
    found = run(week(1), [0, 1, 5])
    export = read_export(data)
    assert found == CountRun(
        cycle=1,
        run_at=at(week(1))(),
        data_version=export.data_version,
        matches_sha256=export.matches_sha256,
        rows_after_run_date=0,
        eligible_in_window=3,
        eligible_by_group=GroupCounts(3, 0, 0, 0),
        missed_mondays=(),
        stop=None,
    )
    assert read_runs(Records(folder), 1) == [found]
    kept = folder / "exports" / export.data_version / "matches.csv"
    assert kept.read_bytes() == export.matches


def test_the_scores_change_nothing(run: Callable[..., CountRun]) -> None:
    readable = run(week(1), [0, 1, 5])
    unreadable = run(week(2), [0, 1, 5], games="unreadable")
    assert unreadable.eligible_in_window == readable.eligible_in_window == 3


SINGLES = {"rating_format": "singles", "team_a": player(1), "team_b": player(3)}
RALLY = {"scoring": "rally", "points_to": "21"}


def of_every_group(days: dict[str, int], start: date = START) -> list[dict[str, str]]:
    """Five matches of doubles and five of singles, then so many of each group, one a day."""
    changes = {
        "side_out_doubles": {},
        "side_out_singles": SINGLES,
        "rally_doubles": RALLY,
        "rally_singles": SINGLES | RALLY,
    }
    before = [(LOCK - timedelta(days=9), one) for one in ({}, SINGLES) for _ in range(5)]
    window = [
        (start + timedelta(days=day), changes[group])
        for group, many in days.items()
        for day in range(many)
    ]
    return [
        match_row(number, played_on=str(day), sequence=str(number), **change)
        for number, (day, change) in enumerate([*before, *window], start=1)
    ]


BY_GROUP = {"side_out_doubles": 1, "side_out_singles": 2, "rally_doubles": 3, "rally_singles": 4}


def test_a_run_counts_every_group_and_never_reads_a_score(data: Path, folder: Path) -> None:
    rows = of_every_group(BY_GROUP)
    (data / "matches.csv").write_bytes(csv_bytes(*rows))
    readable = run_count(data, folder, at(week(1)))
    assert readable.eligible_by_group == GroupCounts(**BY_GROUP)
    assert readable.eligible_in_window == 1
    unreadable = [row | {"games": "unreadable"} for row in rows]
    (data / "matches.csv").write_bytes(csv_bytes(*unreadable))
    assert run_count(data, folder, at(week(2))).eligible_by_group == readable.eligible_by_group


@pytest.mark.parametrize("changes", [SINGLES, RALLY, SINGLES | RALLY])
def test_only_side_out_doubles_close_a_window(
    run: Callable[..., CountRun], changes: dict[str, str]
) -> None:
    found = run(week(1), [0] * 450, **changes)
    assert (found.stop, found.eligible_in_window) == (None, 0)
    assert max(asdict(found.eligible_by_group).values()) == 450


def test_every_group_is_counted_up_to_the_stopping_date(data: Path, folder: Path) -> None:
    doubles = rows([0] * 399 + [2])
    late = of_every_group({"side_out_singles": 5})[5:]
    late = [row | {"match_id": f"M-TEST-0001-{n:04d}"} for n, row in enumerate(late)]
    (data / "matches.csv").write_bytes(csv_bytes(*doubles, *late))
    found = run_count(data, folder, at(week(1)))
    assert found.stop.played_on == START + timedelta(days=2)
    # The days 0, 1 and 2 of the five of singles.
    assert found.eligible_by_group == GroupCounts(400, 3, 0, 0)


def test_the_command_prints_a_line_for_each_group(
    data: Path, folder: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    (data / "matches.csv").write_bytes(csv_bytes(*of_every_group(BY_GROUP)))
    monkeypatch.setattr(count, "run_count", lambda *args: run_count(*args, at(week(1))))
    assert main(["count", "--data", str(data), "--records", str(folder)]) == 0
    lines = capsys.readouterr().out.splitlines()
    place = lines.index("eligible matches in the window: 1")
    assert lines[place + 1 : place + 6] == [
        "eligible by group, of which only the first closes the window:",
        "  side-out doubles: 1",
        "  side-out singles: 2",
        "  rally doubles: 3",
        "  rally singles: 4",
    ]


def test_rows_after_the_run_date_are_left_out_and_reported(run: Callable[..., CountRun]) -> None:
    # Day 6 is the run's own date, and day 7 is the next one.
    found = run(week(1), [0, 6, 7, 300])
    assert (found.eligible_in_window, found.rows_after_run_date) == (2, 2)


def test_a_future_row_cannot_set_the_stop(run: Callable[..., CountRun]) -> None:
    found = run(week(1), [0] * 399 + [7])
    assert (found.stop, found.rows_after_run_date) == (None, 1)


def test_the_first_run_that_shows_400_sets_the_stop(run: Callable[..., CountRun]) -> None:
    assert run(week(1), [0] * 200 + [2] * 199).stop is None
    found = run(week(2), [0] * 200 + [2] * 199 + [4, 4, 9])
    day = START + timedelta(days=4)
    assert found.stop == Stop(day, True, week(2), found.data_version)
    # Both matches on the stopping date are in the window, and the later one is not.
    assert found.eligible_in_window == 401


def test_no_later_run_moves_the_stop(run: Callable[..., CountRun]) -> None:
    first = run(week(1), [0] * 399 + [4])
    # A late confirmation puts the 400th match on an earlier date.
    later = run(week(2), [0] * 399 + [1, 4, 9])
    assert later.stop == first.stop
    assert later.eligible_in_window == 401
    # A cancelled match leaves fewer than 400, and the stop stands.
    assert run(week(3), [0] * 300).stop == first.stop


def test_a_window_ends_after_twelve_months(run: Callable[..., CountRun]) -> None:
    end = FIRST.twelve_month_date
    monday = end + timedelta(days=-end.weekday() % 7)
    found = run(monday, [0, 1, 380])
    assert found.stop == Stop(end, False, monday, found.data_version)
    assert found.eligible_in_window == 2


def test_missed_mondays_are_listed(run: Callable[..., CountRun]) -> None:
    run(week(2), [0])
    assert run(week(4), [0]).missed_mondays == (week(1), week(3))


def test_a_monday_is_counted_once(run: Callable[..., CountRun], folder: Path) -> None:
    first = run(week(1), [0])
    with pytest.raises(ExistingRecordError):
        run(week(1), [0, 1])
    assert read_runs(Records(folder), 1) == [first]


def test_a_run_dated_before_an_earlier_one_is_refused(run: Callable[..., CountRun]) -> None:
    run(week(3), [0])
    with pytest.raises(CountError, match="later"):
        run(week(2), [0])


@pytest.mark.parametrize(
    "clock", [at(week(1), hour=10), at(week(1) + timedelta(days=1)), at(week(1), hour=23)]
)
def test_a_run_outside_the_session_is_refused(
    clock: Callable[[], datetime], data: Path, folder: Path
) -> None:
    # There is no matches.csv, so this also shows that the time is checked first.
    with pytest.raises(SessionError):
        run_count(data, folder, clock)


def test_the_lock_date_is_not_in_the_window(run: Callable[..., CountRun], folder: Path) -> None:
    with pytest.raises(CountError, match="2027-03-02"):
        run(LOCK, [])
    assert read_runs(Records(folder), 1) == []


def test_nothing_is_counted_before_a_lock(data: Path, tmp_path: Path) -> None:
    with pytest.raises(CountError, match="no cycle is locked"):
        run_count(data, tmp_path / "empty", at(week(1)))


def test_a_bad_row_leaves_no_record(run: Callable[..., CountRun], folder: Path) -> None:
    with pytest.raises(InputError):
        run(week(1), [0], team_a=player(1))
    assert not (folder / "counts").exists()
    assert not (folder / "exports").exists()


def test_the_open_cycle_is_the_last_one_locked(run: Callable[..., CountRun], folder: Path) -> None:
    second = replace(FIRST, cycle=2, lock_date=week(1), window_start=week(1) + timedelta(days=1))
    records = Records(folder)
    records.write_pending(2, COMMIT, encode(second), b"history")
    assert run(week(1), [0, 8]).cycle == 1
    records.finish(2, COMMIT)
    found = run(week(2), [0, 8])
    assert (found.cycle, found.eligible_in_window) == (2, 1)


def test_a_record_is_read_back(run: Callable[..., CountRun]) -> None:
    run(week(2), [0])
    found = run(week(3), [0] * 400)
    assert decode(CountRun, encode(found)) == found


@pytest.fixture
def command(data: Path, folder: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The arguments of a count on the second Monday after the lock."""
    (data / "matches.csv").write_bytes(csv_bytes(*rows([0] * 400 + [90])))
    real = count.run_count
    monkeypatch.setattr(count, "run_count", lambda *args: real(*args, at(week(2))))
    return ["count", "--data", str(data), "--records", str(folder)]


def test_the_command_prints_counts_and_dates_only(
    command: list[str], data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(command) == 0
    version = read_export(data).data_version
    assert capsys.readouterr().out.splitlines() == [
        "cycle: 1",
        f"data_version: {version}",
        "eligible matches in the window: 400",
        "eligible by group, of which only the first closes the window:",
        "  side-out doubles: 400",
        "  side-out singles: 0",
        "  rally doubles: 0",
        "  rally singles: 0",
        "rows dated after today, left out: 1",
        "missed Mondays: 2027-03-08",
        "stopping date: 2027-03-02 (400 reached), "
        f"set by the run of 2027-03-15 on data version {version}",
        "Cycle 2 locks in this session, before 10:00 UTC.",
    ]


def test_the_command_says_when_a_lock_is_unfinished(
    command: list[str], folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    Records(folder).write_pending(2, COMMIT, encode(FIRST), b"history")
    assert main(command) == 0
    assert "A lock of cycle 2 was started and may be unfinished." in capsys.readouterr().out
