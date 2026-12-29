# SPDX-License-Identifier: AGPL-3.0-or-later
"""What monitoring scores, with which engine, and which cycles and counts it handles."""

import inspect
import json
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from open_engine import Config, prequential_predictions

from conftest import csv_bytes, player
from monitor_data import (
    CALM,
    CFG,
    ENGINE,
    EVEN_HISTORY,
    FEW,
    LOCK_DATE,
    MONDAYS,
    NOW,
    OTHER_ENGINE,
    Folder,
    Row,
    ledger_of,
    record_of,
    sha256,
    spread,
    window_rows,
)
from open_evaluation import OpenEvalError, monitor
from open_evaluation.clock import utc_now
from open_evaluation.cycle_data import CycleData, build_cycle_data
from open_evaluation.dataset import parse_matches
from open_evaluation.eligibility import eligible
from open_evaluation.metrics import bin_index
from open_evaluation.monitor import LeftAlone, Monitored, MonitorError
from open_evaluation.monitor_record import read_monitoring
from open_evaluation.records import ExistingRecordError, RecordsError
from open_evaluation.release import EngineMismatchError, check_installed
from open_evaluation.rows import build_table, by_date, engine_values, estimate, point_share
from score_data import NO_CANDIDATE
from score_repo import HISTORY, LATE, WINDOW, ScorePlace
from test_lock_record import CANDIDATE

START = LOCK_DATE + timedelta(days=1)
SMALL = [*EVEN_HISTORY, *window_rows(spread(START, MONDAYS[0], 30), CALM)]


@pytest.fixture
def folder(tmp_path: Path, no_flush: None) -> Folder:
    return Folder(tmp_path / "records")


def done(steps: list[Monitored | LeftAlone]) -> list[tuple[int, date]]:
    return [(one.run.cycle, one.run.count_date) for one in steps if isinstance(one, Monitored)]


def cycle_data(rows: list[Row], stop: date) -> CycleData:
    return build_cycle_data(
        parse_matches(csv_bytes(*rows)),
        lock_date=LOCK_DATE,
        stop=stop,
        cfg=CFG,
        plan=NO_CANDIDATE,
        wheel=None,
    )


# What is scored.


@pytest.mark.parametrize("stop", [None, date(2027, 3, 11)])
def test_a_count_is_scored_as_score_would(stop: date | None, folder: Folder) -> None:
    """Rally, singles and declined matches are not scored, nor those of the lock date."""
    repeats = [
        WINDOW[0]
        | {
            "match_id": f"M-TEST-0000-{7000 + number}",
            "played_on": str(START + timedelta(days=number)),
            "match_type": "self_reported",
            "event": "",
        }
        for number in range(8)
    ]
    on_lock_date = [
        WINDOW[place] | {"match_id": f"M-TEST-0000-{7100 + place}", "played_on": str(LOCK_DATE)}
        for place in range(6)
    ]
    rows = [*HISTORY, LATE, *on_lock_date, *WINDOW, *repeats]
    folder.lock()
    folder.count(date(2027, 3, 15), rows, stop=stop)
    folder.monitor()
    [run] = read_monitoring(folder.store, 1)
    data = cycle_data(rows, stop or date(2027, 3, 15))
    assert data.disagreements > 0
    # The lock date is history, though its matches are eligible and predicted.
    ready = {match.match_id for match in eligible(data.ledger, CFG)} & data.locked.keys()
    assert ready >= {row["match_id"] for row in on_lock_date}
    assert min(match.played_on for match in data.scored) == START
    assert len(data.scored) < len(data.window)
    assert run.scored_matches == len(data.scored)

    table = build_table(data, FEW)
    assert table.common == data.scored
    # The records of monitoring are private, so they have the intervals on these few dates.
    private = {
        name: estimate(data.scored, one, FEW, private=True)
        for name, one in engine_values(data.scored, data.locked).items()
    }
    expected = {
        name: (one.value, one.two_way.low, one.two_way.high) for name, one in private.items()
    }
    metrics = table.rows[0].metrics
    assert {name: one.value for name, one in metrics.items()} == {
        name: value for name, (value, *_) in expected.items()
    }
    assert all(one.two_way is None for one in metrics.values())
    assert {one.name: (one.value, one.low, one.high) for one in run.metrics} == expected
    assert list(expected) == [
        "brier", "log_loss", "accuracy", "share_mse", "share_mae", "favourite_bias"
    ]  # fmt: skip
    # The engine's own defaults would have given other numbers.
    defaults = table.rows[1].metrics
    assert all(defaults[one.name].value != one.value for one in run.metrics if one.name == "brier")

    found = [data.locked[match.match_id] for match in data.scored]
    won = [float(sum((a > b) - (a < b) for a, b in match.games) > 0) for match in data.scored]
    shares = [point_share(match) for match in data.scored]
    for bins, predicted, observed in (
        (run.reliability, [one.win_probability for one in found], won),
        (run.point_share, [one.expected for one in found], shares),
    ):
        places = [bin_index(value) for value in predicted]
        assert [one.lower for one in bins] == [index / 10 for index in sorted(set(places))]
        for one, index in zip(bins, sorted(set(places)), strict=True):
            members = [place for place, other in enumerate(places) if other == index]
            matches = [data.scored[place] for place in members]
            values = [observed[place] for place in members]
            interval = by_date(matches, values, FEW, private=True)
            assert one.count == len(members)
            assert one.predicted == pytest.approx(
                sum(predicted[place] for place in members) / len(members), abs=1e-12
            )
            assert one.observed == pytest.approx(estimate(matches, values, FEW).value, abs=1e-12)
            assert (one.low, one.high) == (
                (None, None) if interval is None else (interval.low, interval.high)
            )


@pytest.mark.parametrize(
    ("stop", "last"), [(None, MONDAYS[1]), (date(2027, 3, 12), date(2027, 3, 12))]
)
def test_nothing_after_the_cut_affects_a_record(
    stop: date | None, last: date, tmp_path: Path, no_flush: None
) -> None:
    """The cut is the count's date, and the stop once a count set it."""
    rows = [*EVEN_HISTORY, *window_rows(spread(START, date(2027, 3, 18), 200), CALM)]
    after = [row for row in rows if row["played_on"] > str(last)]
    on_it = [row for row in rows if row["played_on"] == str(last)]
    assert after and on_it
    others = {"games": "0-11", "rating_format": "doubles"}
    changed = [row | others if row in after else row for row in rows]
    # New players, and one match fewer, too.
    changed[-1] = changed[-1] | {"team_b": f"{player(900)};{player(901)}", "confirmed_teams": ""}
    del changed[-2]
    found = []
    for name, export in (("first", rows), ("second", changed)):
        folder = Folder(tmp_path / name)
        folder.lock()
        run = folder.count(MONDAYS[1], export, stop=stop)
        folder.monitor()
        record = json.loads(folder.files()["2027-03-15.json"])
        assert record.pop("matches_sha256") == run.matches_sha256 == sha256(export)
        assert record.pop("data_version") == run.data_version
        found.append(record)
    assert found[0] == found[1]
    window = [match for match in ledger_of(rows, last) if match.played_on >= START]
    assert found[0]["scored_matches"] == len(window) > 100


def test_a_window_with_no_scored_match_has_no_metrics(folder: Folder) -> None:
    folder.lock()
    folder.count(MONDAYS[0], EVEN_HISTORY)
    folder.monitor()
    [run] = read_monitoring(folder.store, 1)
    assert run.scored_matches == 0
    assert (run.metrics, run.reliability, run.point_share, run.checkpoints) == ((), (), (), ())


# The engine.


def test_only_the_locked_parameters_predict_and_no_candidate(
    tmp_path: Path, no_flush: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: object, **options: object) -> None:
        raise AssertionError("a candidate was asked")

    monkeypatch.setattr("open_evaluation.engine_run.predict_candidate", refuse)
    monkeypatch.setattr("open_evaluation.cycle_data.predict_candidate", refuse)
    used: list[str] = []

    def spy(*args: object, cfg: Config, **options: object) -> object:
        used.append(cfg.parameter_fingerprint())
        return prequential_predictions(*args, cfg=cfg, **options)

    monkeypatch.setattr("open_evaluation.predict.prequential_predictions", spy)
    files = []
    for name, candidate in (("without", None), ("with", CANDIDATE)):
        folder = Folder(tmp_path / name)
        folder.lock(record_of(candidate=candidate, rule="feature"))
        folder.count(MONDAYS[0], SMALL)
        folder.monitor()
        files.append(folder.files())
    assert files[0] == files[1] != {}
    assert set(used) == {ENGINE.parameter_fingerprint}
    assert Config().parameter_fingerprint() != ENGINE.parameter_fingerprint


def test_the_installed_engine_is_the_locked_one() -> None:
    cfg = check_installed(ENGINE)
    assert cfg.parameter_fingerprint() == ENGINE.parameter_fingerprint


WRONG = [
    ({"version": "1.0.1"}, f"version {ENGINE.version}, not 1.0.1"),
    ({"installed_files_sha256": "e" * 64}, "files"),
    ({"parameter_set": "v0"}, "no parameter set v0"),
    ({"parameter_fingerprint": "e" * 16}, f"fingerprint {ENGINE.parameter_fingerprint}"),
]


@pytest.mark.parametrize(("change", "named"), WRONG)
def test_an_engine_that_is_not_the_locked_one_is_refused(
    change: dict[str, str], named: str, folder: Folder
) -> None:
    with pytest.raises(EngineMismatchError, match=named):
        check_installed(replace(ENGINE, **change))
    folder.lock(record_of(locked_release=replace(ENGINE, **change)))
    folder.count(MONDAYS[0], SMALL)
    with pytest.raises(EngineMismatchError, match=named) as refusal:
        folder.monitor()
    message = str(refusal.value)
    assert "cycle-01-lock" in message and "uv sync --locked" in message
    assert "relock" not in message
    assert folder.files() == {}


def test_an_edited_engine_is_refused(folder: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    folder.lock()
    folder.count(MONDAYS[0], SMALL)
    monkeypatch.setattr("open_evaluation.release.metadata.files", lambda name: [])
    with pytest.raises(EngineMismatchError, match="differs from its wheel"):
        folder.monitor()
    assert folder.files() == {}


def test_the_corrected_lock_is_the_one_that_counts(tmp_path: Path, no_flush: None) -> None:
    right, wrong = record_of(), record_of(locked_release=OTHER_ENGINE)
    repaired, spoiled = Folder(tmp_path / "repaired"), Folder(tmp_path / "spoiled")
    for folder, original, corrected in ((repaired, wrong, right), (spoiled, right, wrong)):
        folder.lock(original)
        folder.count(MONDAYS[0], SMALL)
        folder.correct(original, corrected)
    assert done(repaired.monitor()) == [(1, MONDAYS[0])]
    with pytest.raises(EngineMismatchError):
        spoiled.monitor()


def test_a_pending_correction_does_not_block_monitoring(folder: Folder) -> None:
    original = folder.lock()
    folder.count(MONDAYS[0], SMALL)
    folder.correct(original, record_of(locked_release=OTHER_ENGINE), finished=False)
    assert done(folder.monitor()) == [(1, MONDAYS[0])]


def test_the_refusal_of_an_engine_names_an_unfinished_relock(folder: Folder) -> None:
    original = folder.lock(record_of(locked_release=OTHER_ENGINE))
    folder.count(MONDAYS[0], SMALL)
    folder.correct(original, record_of(), finished=False)
    with pytest.raises(EngineMismatchError, match="unfinished.*open-eval relock again"):
        folder.monitor()


# The cycles.


def two_cycles(folder: Folder, first: object = ENGINE, second: object = ENGINE) -> None:
    """Cycle 1 ends at its second count, and cycle 2 locks in that session and has one count."""
    folder.lock(record_of(locked_release=first))
    folder.count(MONDAYS[0], SMALL)
    folder.count(MONDAYS[1], SMALL, stop=date(2027, 3, 8))
    folder.lock(record_of(2, MONDAYS[1], locked_release=second))
    folder.count(MONDAYS[2], SMALL, cycle=2)


def test_the_last_count_of_a_cycle_is_monitored_after_the_next_lock(folder: Folder) -> None:
    rows = [*EVEN_HISTORY, *window_rows(spread(START, date(2027, 3, 12), 110), CALM)]
    folder.lock()
    folder.count(MONDAYS[0], rows)
    folder.count(MONDAYS[1], rows, stop=date(2027, 3, 12))
    folder.lock(record_of(2, MONDAYS[1]))
    assert done(folder.monitor()) == [(1, MONDAYS[0]), (1, MONDAYS[1])]
    # The look at 100 is in the closing count, when cycle 1 is not the newest any more.
    looks = [[one.matches for one in run.checkpoints] for run in read_monitoring(folder.store, 1)]
    assert looks == [[], [100]]


def test_cycles_are_monitored_oldest_first(folder: Folder) -> None:
    two_cycles(folder)
    assert done(folder.monitor()) == [(1, MONDAYS[0]), (1, MONDAYS[1]), (2, MONDAYS[2])]
    assert folder.monitor() == []


def test_a_count_after_the_stop_is_not_monitored(folder: Folder) -> None:
    folder.lock()
    folder.count(MONDAYS[0], SMALL, stop=date(2027, 3, 5))
    folder.count(MONDAYS[1], SMALL, stop=date(2027, 3, 5))
    assert done(folder.monitor()) == [(1, MONDAYS[0])]


@pytest.mark.parametrize("kind", ["locked", "deviation"])
def test_a_cycle_whose_report_is_written_is_left_alone(kind: str, folder: Folder) -> None:
    two_cycles(folder)
    folder.log_run(kind, report=True)
    assert folder.monitor() == [
        LeftAlone(1),
        Monitored(
            read_monitoring(folder.store, 2)[0],
            folder.root / "monitoring/cycle-02/2027-03-22.json",
        ),
    ]
    assert folder.files(1) == {}
    # The same holds for the newest cycle.
    folder.count(MONDAYS[3], SMALL, cycle=2)
    folder.log_run(kind, cycle=2, report=True)
    assert folder.monitor() == [LeftAlone(1), LeftAlone(2)]


def test_a_cycle_that_was_monitored_in_full_is_not_named(folder: Folder) -> None:
    folder.lock()
    folder.count(MONDAYS[0], SMALL)
    folder.monitor()
    folder.log_run("locked", report=True)
    assert folder.monitor() == []


@pytest.mark.parametrize("kind", ["locked", "deviation", "submitters", "refused"])
def test_a_run_without_a_report_does_not_end_monitoring(kind: str, folder: Folder) -> None:
    two_cycles(folder)
    folder.log_run(kind, report=False)
    assert done(folder.monitor())[:2] == [(1, MONDAYS[0]), (1, MONDAYS[1])]


def test_a_later_failed_run_does_not_reopen_a_cycle(folder: Folder) -> None:
    two_cycles(folder)
    folder.log_run("locked", report=True)
    folder.log_run("locked", report=False)
    assert folder.monitor()[0] == LeftAlone(1)


def test_a_real_score_ends_monitoring(scoring: ScorePlace) -> None:
    folder = Folder(scoring.records)
    scoring.fail_locked()
    steps = folder.monitor()
    assert done(steps) == [(1, date(2027, 3, 15))]
    (folder.root / "monitoring/cycle-01/2027-03-15.json").unlink()
    scoring.score()
    assert folder.monitor() == [LeftAlone(1)]


def test_the_engine_of_an_older_cycle_does_not_stop_the_newest(folder: Folder) -> None:
    two_cycles(folder, first=OTHER_ENGINE)
    steps = []
    with pytest.raises(EngineMismatchError, match="cycle-01-lock") as refusal:
        for step in monitor.run_monitor(folder.root, clock=lambda: NOW, resamples=FEW):
            steps.append(step)
    assert done(steps) == [(2, MONDAYS[2])]
    assert "cycle-02-lock" not in str(refusal.value)
    assert (folder.files(1), list(folder.files(2))) == ({}, ["2027-03-22.json"])


def test_every_cycle_with_another_engine_is_named(folder: Folder) -> None:
    two_cycles(folder, first=OTHER_ENGINE, second=OTHER_ENGINE)
    with pytest.raises(EngineMismatchError, match="cycle-01-lock.*cycle-02-lock"):
        folder.monitor()


def test_without_a_lock_there_is_nothing_to_monitor(folder: Folder) -> None:
    with pytest.raises(MonitorError, match="no cycle is locked"):
        folder.monitor()
    folder.store.write_pending(1, "a" * 40, b"{}", b"history")
    with pytest.raises(MonitorError, match="lock of cycle 1 is unfinished.*Run lock again"):
        folder.monitor()


def test_a_lock_without_a_count_leaves_nothing_to_do(folder: Folder) -> None:
    folder.lock()
    assert folder.monitor() == []


# Exports, interruptions and time.


def test_an_export_that_is_gone_is_recorded_and_the_next_count_goes_on(folder: Folder) -> None:
    folder.lock()
    gone = folder.count(MONDAYS[0], EVEN_HISTORY)
    folder.count(MONDAYS[1], SMALL)
    folder.export_file(gone).unlink()
    folder.monitor()
    first, second = read_monitoring(folder.store, 1)
    assert (first.export_kept, first.scored_matches, first.metrics) == (False, None, ())
    assert (second.export_kept, second.scored_matches) == (True, 30)


def test_an_export_that_is_another_file_stops_the_command(folder: Folder) -> None:
    folder.lock()
    run = folder.count(MONDAYS[0], SMALL)
    folder.export_file(run).write_bytes(csv_bytes(*EVEN_HISTORY))
    with pytest.raises(RecordsError, match="not the file"):
        folder.monitor()
    assert folder.files() == {}


def test_an_export_that_cannot_be_read_waits_for_newer_code(
    folder: Folder, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder.lock()
    unreadable = [*SMALL[:-1], SMALL[-1] | {"games": "x"}]
    for day, rows in zip(MONDAYS, (SMALL, unreadable, SMALL), strict=False):
        folder.count(day, rows)
    with pytest.raises(OpenEvalError, match="2027-03-15.*games"):
        folder.monitor()
    assert list(folder.files()) == ["2027-03-08.json"]
    first = folder.files()["2027-03-08.json"]

    monkeypatch.setattr(
        monitor, "parse_matches", lambda data: parse_matches(data.replace(b",x,", b",11-5,"))
    )
    assert done(folder.monitor()) == [(1, MONDAYS[1]), (1, MONDAYS[2])]
    assert folder.files()["2027-03-08.json"] == first


def test_an_unreadable_export_of_an_older_cycle_does_not_stop_the_newest(folder: Folder) -> None:
    unreadable = [*SMALL[:-1], SMALL[-1] | {"games": "x"}]
    folder.lock()
    folder.count(MONDAYS[0], unreadable)
    folder.count(MONDAYS[1], SMALL, stop=date(2027, 3, 8))
    folder.lock(record_of(2, MONDAYS[1]))
    folder.count(MONDAYS[2], SMALL, cycle=2)
    folder.lock(record_of(3, MONDAYS[2], locked_release=OTHER_ENGINE))
    folder.count(MONDAYS[3], SMALL, cycle=3)
    steps = []
    with pytest.raises(MonitorError, match="2027-03-08 of cycle 1.*games.*cycle-03-lock"):
        for step in monitor.run_monitor(folder.root, clock=lambda: NOW, resamples=FEW):
            steps.append(step)
    assert done(steps) == [(2, MONDAYS[2])]
    # The cycle stops at that count, because a later one can need its looks.
    assert folder.files(1) == {}


def test_an_exports_folder_that_is_away_records_nothing(folder: Folder) -> None:
    folder.lock()
    folder.count(MONDAYS[0], SMALL)
    exports, away = folder.root / "exports", folder.root / "away"
    exports.rename(away)
    with pytest.raises(RecordsError, match="cannot be read"):
        folder.monitor()
    assert folder.files() == {}
    away.rename(exports)
    assert done(folder.monitor()) == [(1, MONDAYS[0])]


def test_a_report_that_is_written_meanwhile_ends_monitoring(
    folder: Folder, monkeypatch: pytest.MonkeyPatch
) -> None:
    two_cycles(folder)
    calls: list[bytes] = []

    def score_meanwhile(data: bytes) -> object:
        calls.append(data)
        if len(calls) == 2:
            folder.log_run("locked", report=True)
        return parse_matches(data)

    monkeypatch.setattr(monitor, "parse_matches", score_meanwhile)
    steps = folder.monitor()
    assert steps[1] == LeftAlone(1)
    assert done(steps) == [(1, MONDAYS[0]), (2, MONDAYS[2])]
    assert list(folder.files(1)) == ["2027-03-08.json"]


def test_a_kill_between_two_counts_loses_nothing(
    folder: Folder, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder.lock()
    for day in MONDAYS[:3]:
        folder.count(day, SMALL)
    calls: list[bytes] = []

    def kill(data: bytes) -> object:
        calls.append(data)
        if len(calls) == 3:
            raise KeyboardInterrupt
        return parse_matches(data)

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(monitor, "parse_matches", kill)
        folder.monitor()
    assert list(folder.files()) == ["2027-03-08.json", "2027-03-15.json"]
    assert done(folder.monitor()) == [(1, MONDAYS[2])]


def test_a_second_process_that_was_faster_keeps_its_record(
    folder: Folder, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder.lock()
    folder.count(MONDAYS[0], SMALL)
    others: list[dict[str, bytes]] = []

    def slower(data: bytes) -> object:
        with monkeypatch.context() as patch:
            patch.setattr(monitor, "parse_matches", parse_matches)
            folder.monitor(NOW - timedelta(hours=1))
        others.append(folder.files())
        return parse_matches(data)

    monkeypatch.setattr(monitor, "parse_matches", slower)
    with pytest.raises(ExistingRecordError, match="Run monitor again"):
        folder.monitor()
    assert [folder.files()] == others
    assert b"11:00:05" in others[0]["2027-03-08.json"]


def test_the_time_is_recorded_in_utc_at_any_hour_of_any_day(folder: Folder) -> None:
    folder.lock()
    folder.count(MONDAYS[0], SMALL)
    folder.monitor(datetime.fromisoformat("2027-03-13T23:30:00-05:00"))
    record = json.loads(folder.files()["2027-03-08.json"])
    assert record["monitored_at"] == "2027-03-14T04:30:00+00:00"


def test_a_clock_without_a_zone_is_refused(folder: Folder) -> None:
    folder.lock()
    folder.count(MONDAYS[0], SMALL)
    with pytest.raises(MonitorError, match="time zone"):
        folder.monitor(datetime(2027, 3, 8, 9))
    assert folder.files() == {}


def test_the_defaults_are_the_real_clock_and_the_resamples_of_the_method() -> None:
    parameters = inspect.signature(monitor.run_monitor).parameters
    assert list(parameters) == ["records", "clock", "resamples"]
    assert parameters["clock"].default is utc_now
    assert parameters["resamples"].default == 2000
