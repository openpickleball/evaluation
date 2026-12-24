# SPDX-License-Identifier: AGPL-3.0-or-later
"""The three looks of METHOD.md section 12, and the alarm."""

import math
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from conftest import match_id
from monitor_data import (
    CALM,
    EVEN_HISTORY,
    FEW,
    LOCK_DATE,
    MONDAYS,
    NOW,
    STRONG_HISTORY,
    UPSET,
    Folder,
    Row,
    favourite_biases,
    league_row,
    ledger_of,
    spread,
    window_rows,
)
from open_evaluation import monitor
from open_evaluation.intervals import Interval, two_way_interval
from open_evaluation.monitor_record import MonitorRun, alarm_goes_off, read_monitoring
from open_evaluation.rows import Estimate

START = LOCK_DATE + timedelta(days=1)


@pytest.fixture
def folder(tmp_path: Path, no_flush: None) -> Folder:
    return Folder(tmp_path / "records")


@dataclass(frozen=True)
class Played:
    match_id: str
    played_on: date
    players: tuple[str, ...]


def runs(folder: Folder) -> tuple[MonitorRun, ...]:
    return read_monitoring(folder.store, 1)


def looks(folder: Folder) -> list[list[int]]:
    return [[one.matches for one in run.checkpoints] for run in runs(folder)]


def four_exports() -> list[list[Row]]:
    """Exports whose scored sets have 90, 130, 95 and 310 matches."""
    days = [
        *spread(START, MONDAYS[0], 90),
        *spread(MONDAYS[0] + timedelta(days=1), MONDAYS[1], 40),
        *spread(MONDAYS[1] + timedelta(days=1), MONDAYS[3], 180),
    ]
    rows = window_rows(days, CALM)
    # The third lacks 35 of the matches that the second had.
    exports = [rows[:90], rows[:130], [*rows[:90], *rows[125:130]], rows]
    return [[*EVEN_HISTORY, *one] for one in exports]


def test_each_checkpoint_is_looked_at_once_at_the_first_count_that_reaches_it(
    folder: Folder,
) -> None:
    folder.lock()
    for day, rows in zip(MONDAYS, four_exports(), strict=False):
        folder.count(day, rows)
    folder.monitor()
    assert [run.scored_matches for run in runs(folder)] == [90, 130, 95, 310]
    assert looks(folder) == [[], [100], [], [200, 300]]


def test_a_monitoring_that_is_made_up_late_gives_the_same_records(
    tmp_path: Path, no_flush: None
) -> None:
    weekly, late = Folder(tmp_path / "weekly"), Folder(tmp_path / "late")
    for folder in (weekly, late):
        folder.lock()
    for day, rows in zip(MONDAYS, four_exports(), strict=False):
        weekly.count(day, rows)
        late.count(day, rows)
        weekly.monitor(datetime.combine(day, NOW.timetz()))
    late.monitor()
    assert len(late.files()) == 4
    for (name, first), (other, second) in zip(
        weekly.files().items(), late.files().items(), strict=True
    ):
        assert name == other
        then = f'"monitored_at": "{name.removesuffix(".json")}T12:00:05+00:00"'.encode()
        assert then in first
        assert first.replace(then, b'"monitored_at": "2027-03-30T12:00:05+00:00"') == second


def test_a_checkpoint_is_the_first_matches_in_order_of_play(folder: Folder) -> None:
    """Untimed matches come first in a day, by sequence, and then the timed ones by instant.

    Every id and the order in the file say something else.
    """
    rows: list[Row] = []
    scores = ("11-0", "9-11", "11-8", "0-11", "11-5", "4-11", "11-10")
    for place in range(120):
        day, turn = divmod(place, 40)
        if turn < 20:
            when = {"sequence": str(turn)}
        else:
            # 05:20 to 06:55 UTC, written in turn with two offsets that sort the other way.
            minute = 320 + 5 * (turn - 20)
            offset = (5, -3)[turn % 2]
            hour, rest = divmod(minute + 60 * offset, 60)
            clock = f"{hour:02d}:{rest:02d}:00{offset:+03d}:00"
            when = {"played_at": f"{START + timedelta(days=day)}T{clock}"}
        rows.append(
            league_row(
                5000 - place,
                place % 25,
                START + timedelta(days=day),
                scores[place % len(scores)].replace("11-10", "12-10"),
                **when,
            )
        )
    shuffled = rows.copy()
    random.Random(3).shuffle(shuffled)
    export = [*shuffled, *STRONG_HISTORY]
    folder.lock()
    folder.count(MONDAYS[0], export)
    folder.monitor()

    bias = favourite_biases(ledger_of(export, MONDAYS[0]))

    def mean(chosen: list[Row]) -> float:
        return math.fsum(bias[row["match_id"]] for row in chosen) / len(chosen)

    [run] = runs(folder)
    [look] = run.checkpoints
    assert run.scored_matches == 120
    assert look.estimate == pytest.approx(mean(rows[:100]), abs=1e-12)
    by_id = sorted(rows, key=lambda row: (row["played_on"], row["match_id"]))
    for wrong in (shuffled[:100], by_id[:100], rows[-100:], rows):
        assert abs(look.estimate - mean(wrong)) > 1e-6


def test_each_look_has_the_two_way_interval_of_its_own_matches(folder: Folder) -> None:
    export = [*EVEN_HISTORY, *window_rows(spread(START, MONDAYS[0], 310), CALM)]
    folder.lock()
    folder.count(MONDAYS[0], export)
    folder.monitor()
    ledger = ledger_of(export, MONDAYS[0])
    bias = favourite_biases(ledger)
    window = [match for match in ledger if match.played_on >= START]
    [run] = runs(folder)
    assert [one.matches for one in run.checkpoints] == [100, 200, 300]
    for look in run.checkpoints:
        first = window[: look.matches]
        expected = two_way_interval(
            [Played(one.match_id, one.played_on, one.team_a + one.team_b) for one in first],
            [bias[one.match_id] for one in first],
            FEW,
        )
        found = (look.estimate, look.low, look.high)
        assert found == pytest.approx((expected.estimate, expected.low, expected.high), abs=1e-12)


UP, DOWN = math.nextafter(0.03, 1), math.nextafter(-0.03, -1)
TINY = math.nextafter(0.0, 1)


@pytest.mark.parametrize(
    ("estimate", "low", "high", "alarm"),
    [
        (0.05, 0.01, 0.09, True),
        (-0.05, -0.09, -0.01, True),
        # The estimate on the edge, and the next number outside it.
        (0.03, 0.01, 0.05, False),
        (UP, 0.01, 0.05, True),
        (-0.03, -0.05, -0.01, False),
        (DOWN, -0.05, -0.01, True),
        # The interval touches 0, and then does not.
        (0.05, 0.0, 0.1, False),
        (0.05, -0.0, 0.1, False),
        (0.05, TINY, 0.1, True),
        (-0.05, -0.1, 0.0, False),
        (-0.05, -0.1, -0.0, False),
        (-0.05, -0.1, -TINY, True),
        # Only one of the two.
        (0.05, -0.01, 0.1, False),
        (-0.05, -0.1, 0.01, False),
        (0.02, 0.01, 0.03, False),
        (-0.02, -0.03, -0.01, False),
        # The matches give no interval.
        (0.5, None, None, False),
        (-0.5, None, None, False),
    ],
)
def test_the_alarm_needs_both_conditions(
    estimate: float, low: float | None, high: float | None, alarm: bool
) -> None:
    assert alarm_goes_off(estimate, low, high) is alarm


def test_favourites_that_do_far_worse_than_predicted_raise_the_alarm(folder: Folder) -> None:
    """Every favourite won its history 11-1 and loses the window 4-11."""
    folder.lock()
    rows = window_rows(spread(START, MONDAYS[0], 110), UPSET)
    folder.count(MONDAYS[0], [*STRONG_HISTORY, *rows])
    folder.monitor(resamples=200)
    [run] = runs(folder)
    [look] = run.checkpoints
    assert look.alarm
    assert look.estimate < -0.03
    assert look.high is not None and look.high < 0


def test_matches_of_one_date_give_a_look_without_an_interval(folder: Folder) -> None:
    folder.lock()
    rows = window_rows([START] * 110, UPSET)
    folder.count(MONDAYS[0], [*STRONG_HISTORY, *rows])
    folder.monitor()
    later = window_rows([MONDAYS[1]] * 5, UPSET, start=2001)
    folder.count(MONDAYS[1], [*STRONG_HISTORY, *rows, *later])
    folder.monitor()
    first, second = runs(folder)
    [look] = first.checkpoints
    assert (look.matches, look.low, look.high, look.alarm) == (100, None, None, False)
    assert look.estimate < -0.03
    assert [(one.low, one.high) for one in first.metrics] == [(None, None)] * 6
    # The look counts, so the next count does not repeat it.
    assert second.checkpoints == ()


def test_the_first_matches_of_one_date_lack_an_interval_that_all_have(folder: Folder) -> None:
    folder.lock()
    rows = window_rows([START] * 100 + [MONDAYS[0]] * 10, UPSET)
    folder.count(MONDAYS[0], [*STRONG_HISTORY, *rows])
    folder.monitor()
    [run] = runs(folder)
    assert [(one.low, one.high) for one in run.checkpoints] == [(None, None)]
    assert all(one.low is not None for one in run.metrics)


@pytest.mark.parametrize(
    ("value", "low", "high", "alarm"),
    [(UP, TINY, 0.1, True), (DOWN, -0.1, -TINY, True), (0.03, TINY, 0.1, False)],
)
def test_a_run_decides_the_alarm_on_unrounded_numbers(
    value: float,
    low: float,
    high: float,
    alarm: bool,
    folder: Folder,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    given = Estimate(100, value, Interval(value, low, high), None)
    monkeypatch.setattr(monitor, "estimate", lambda *args: given)
    folder.lock()
    rows = window_rows(spread(START, MONDAYS[0], 100), CALM)
    folder.count(MONDAYS[0], [*EVEN_HISTORY, *rows])
    [step] = folder.monitor()
    assert isinstance(step, monitor.Monitored)
    [look] = step.run.checkpoints
    assert (look.estimate, look.low, look.high, look.alarm) == (value, low, high, alarm)


def test_exactly_the_matches_of_a_checkpoint_reach_it(folder: Folder) -> None:
    folder.lock()
    rows = window_rows(spread(START, MONDAYS[1], 100), CALM)
    assert rows[-1]["match_id"] == match_id(1100)
    folder.count(MONDAYS[0], [*EVEN_HISTORY, *rows[:-1]])
    folder.count(MONDAYS[1], [*EVEN_HISTORY, *rows])
    folder.monitor()
    assert runs(folder)[1].scored_matches == 100
    assert looks(folder) == [[], [100]]


def test_the_count_after_one_whose_export_is_gone_has_its_look(folder: Folder) -> None:
    folder.lock()
    rows = [*EVEN_HISTORY, *window_rows(spread(START, MONDAYS[0], 120), CALM)]
    gone = folder.count(MONDAYS[0], rows)
    folder.export_file(gone).unlink()
    folder.count(MONDAYS[1], rows[:-1])
    folder.monitor()
    assert looks(folder) == [[], [100]]
