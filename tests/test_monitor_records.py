# SPDX-License-Identifier: AGPL-3.0-or-later
"""How monitoring records are kept, and how strictly they are read."""

import json
import os
import stat
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from conftest import git
from monitor_data import (
    CALM,
    EVEN_HISTORY,
    LOCK_DATE,
    MONDAYS,
    STRONG_HISTORY,
    Folder,
    league_row,
    spread,
    window_rows,
)
from open_evaluation.monitor_record import counts_to_monitor, read_monitoring
from open_evaluation.paths import PrivatePathError
from open_evaluation.records import (
    ExistingRecordError,
    MissingExportError,
    Records,
    RecordsError,
)
from open_evaluation.typed_json import JsonError

START = LOCK_DATE + timedelta(days=1)
type Json = dict[str, Any]


@pytest.fixture(scope="module")
def monitored(tmp_path_factory: pytest.TempPathFactory) -> dict[str, bytes]:
    """The files of a cycle with four counts: 60, 120 and 250 scored matches, and one gone."""
    folder = Folder(tmp_path_factory.mktemp("monitored") / "records")
    folder.lock()
    rows = window_rows(spread(START, MONDAYS[2], 250), CALM)
    for day, count in zip(MONDAYS, (60, 120, 250), strict=False):
        folder.count(day, [*EVEN_HISTORY, *rows[:count]])
    gone = folder.count(MONDAYS[3], EVEN_HISTORY)
    folder.export_file(gone).unlink()
    folder.monitor()
    return {
        str(path.relative_to(folder.root)): path.read_bytes()
        for path in folder.root.rglob("*")
        if path.is_file()
    }


@pytest.fixture
def folder(monitored: dict[str, bytes], tmp_path: Path) -> Folder:
    """A copy of the cycle that a test can change."""
    for name, data in monitored.items():
        path = tmp_path / "records" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return Folder(tmp_path / "records")


def path_of(folder: Folder, day: date) -> Path:
    return folder.root / "monitoring/cycle-01" / f"{day}.json"


def edit(folder: Folder, day: date, change: Callable[[Json], object]) -> None:
    path = path_of(folder, day)
    record = json.loads(path.read_bytes())
    change(record)
    path.write_text(json.dumps(record))


def test_the_records_are_read_in_order(folder: Folder) -> None:
    found = read_monitoring(folder.store, 1)
    assert [run.count_date for run in found] == list(MONDAYS[:4])
    assert [run.scored_matches for run in found] == [60, 120, 250, None]
    assert [[one.matches for one in run.checkpoints] for run in found] == [[], [100], [200], []]


def test_a_cycle_that_was_never_monitored_has_no_record(folder: Folder) -> None:
    assert read_monitoring(folder.store, 2) == ()


def test_the_last_records_can_be_missing(folder: Folder) -> None:
    path_of(folder, MONDAYS[3]).unlink()
    path_of(folder, MONDAYS[2]).unlink()
    assert len(read_monitoring(folder.store, 1)) == 2


def setting(**values: object) -> Callable[[Json], object]:
    return lambda record: record.update(values)


def in_look(**values: object) -> Callable[[Json], object]:
    return lambda record: record["checkpoints"][0].update(values)


def in_first(part: str, **values: object) -> Callable[[Json], object]:
    return lambda record: record[part][0].update(values)


def empty_bin(record: Json) -> None:
    """Move the matches of the first bin to the next one, so that the sum stays right."""
    first, second = record["point_share"][:2]
    second["count"] += first["count"]
    first["count"] = 0


def no_interval(record: Json) -> None:
    for metric in record["metrics"]:
        metric.update(low=None, high=None)


def metric(name: str, **values: object) -> Callable[[Json], object]:
    def change(record: Json) -> None:
        [found] = [one for one in record["metrics"] if one["name"] == name]
        found.update(values)

    return change


def one_without_interval(record: Json) -> None:
    """The look has none either, so that only the metrics disagree."""
    metric("accuracy", low=None, high=None)(record)
    record["checkpoints"][0].update(low=None, high=None, alarm=False)


def add_look(record: Json, matches: int) -> None:
    look = {"matches": matches, "estimate": 0.0, "low": None, "high": None, "alarm": False}
    record["checkpoints"].append(look)


# Each one starts from the second record: 120 scored matches and the look at 100.
ODD: dict[str, Callable[[Json], object]] = {
    "another cycle": setting(cycle=2),
    "another date": setting(count_date="2027-03-16"),
    "another data version": setting(data_version="e" * 12),
    "another hash": setting(matches_sha256="e" * 64),
    "a time that is not in UTC": setting(monitored_at="2027-03-30T14:00:05+02:00"),
    "a time with no zone": setting(monitored_at="2027-03-30T12:00:05"),
    "a new field": setting(note="x"),
    "a missing field": lambda record: record.pop("metrics"),
    "no number of scored matches": setting(scored_matches=None),
    "a negative number of scored matches": setting(scored_matches=-1),
    "results without an export": setting(export_kept=False),
    "results and a count without an export": setting(export_kept=False, scored_matches=None),
    "a checkpoint that does not exist": in_look(matches=110),
    "a checkpoint above the scored matches": lambda record: add_look(record, 200),
    "a checkpoint twice": lambda record: add_look(record, 100),
    "a checkpoint that was left out": setting(checkpoints=[]),
    "an alarm that did not go off": in_look(alarm=True),
    "an alarm that is hidden": in_look(estimate=0.5, low=0.4, high=0.6, alarm=False),
    "half an interval": in_look(low=None),
    "an interval the wrong way round": in_look(low=0.2, high=0.1),
    "no metrics": setting(metrics=[]),
    "a metric with another name": in_first("metrics", name="share"),
    "a metric with half an interval": in_first("metrics", high=None),
    "no reliability table": setting(reliability=[]),
    "a bin that does not exist": in_first("reliability", lower=0.45),
    "a bin with no matches": empty_bin,
    "a table of other matches": in_first("point_share", count=1000),
    "a share above 1": in_first("point_share", observed=1.5),
    "a predicted mean below its bin": in_first("reliability", predicted=0.01),
    "a predicted mean above its bin": in_first("reliability", predicted=0.99),
    "a Brier score below 0": metric("brier", value=-0.01),
    "a Brier score above 1": metric("brier", value=1.01),
    "a log loss below 0": metric("log_loss", value=-0.01),
    # Probabilities are clipped at 0.000001, and -ln(0.000001) is 13.8155.
    "a log loss above the clip": metric("log_loss", value=13.82),
    "an accuracy below 0": metric("accuracy", value=-0.01),
    "an accuracy above 1": metric("accuracy", value=1.01),
    "a squared error below 0": metric("share_mse", value=-0.01),
    "a squared error above 1": metric("share_mse", value=1.01),
    "an absolute error below 0": metric("share_mae", value=-0.01),
    "an absolute error above 1": metric("share_mae", value=1.01),
    "a bias below -1": metric("favourite_bias", value=-1.01),
    "a bias above 1": metric("favourite_bias", value=1.01),
    "a look with a bias below -1": in_look(estimate=-5.0, low=-6.0, high=-4.0, alarm=True),
    "a look with a bias above 1": in_look(estimate=5.0, low=4.0, high=6.0, alarm=True),
    "one metric without an interval": one_without_interval,
    "a look with an interval that all matches lack": no_interval,
    "a table out of order": lambda record: record["reliability"].reverse(),
}


@pytest.mark.parametrize("name", ODD)
def test_an_odd_record_is_refused(name: str, folder: Folder) -> None:
    before = path_of(folder, MONDAYS[1]).read_bytes()
    edit(folder, MONDAYS[1], ODD[name])
    assert json.loads(path_of(folder, MONDAYS[1]).read_bytes()) != json.loads(before)
    with pytest.raises((RecordsError, JsonError), match="2027-03-15"):
        read_monitoring(folder.store, 1)


def test_the_same_edit_that_changes_nothing_is_read(folder: Folder) -> None:
    """So each refusal above is for its change, and not for the file being written again."""
    edit(folder, MONDAYS[1], lambda record: None)
    assert len(read_monitoring(folder.store, 1)) == 4


@pytest.mark.parametrize(
    "change",
    [
        metric("log_loss", value=13.8155),
        metric("accuracy", value=1),
        metric("favourite_bias", value=-1.0),
        # The mean of equal numbers on an edge can round to just below it.
        lambda record: record["reliability"][0].update(
            predicted=record["reliability"][0]["lower"] - 1e-16
        ),
        lambda record: record["reliability"][0].update(
            predicted=record["reliability"][0]["lower"] + 0.1
        ),
        in_look(low=None, high=None, alarm=False),
    ],
    ids=["log loss", "accuracy", "bias", "lower edge", "upper edge", "look without interval"],
)
def test_a_record_at_the_edge_of_what_can_be_is_read(
    change: Callable[[Json], object], folder: Folder
) -> None:
    edit(folder, MONDAYS[1], change)
    assert len(read_monitoring(folder.store, 1)) == 4


def test_an_interval_can_reach_beyond_the_range_of_its_metric(tmp_path: Path) -> None:
    """The weights of a resample are additive, so its mean can leave the range.

    Four matches on four dates, two of them upsets and two as predicted, do so in the first week
    of a window. On fewer dates there is no interval.
    """
    folder = Folder(tmp_path / "small")
    folder.lock()
    days = [START + timedelta(days=place) for place in range(4)]
    rows = window_rows(days, ["0-11", "11-0"])
    folder.count(MONDAYS[0], [*STRONG_HISTORY, *rows])
    folder.monitor(resamples=200)
    [run] = read_monitoring(folder.store, 1)
    found = {one.name: one for one in run.metrics}
    assert run.scored_matches == 4
    assert found["accuracy"].high is not None and found["accuracy"].high > 1
    assert found["favourite_bias"].low is not None and found["favourite_bias"].low < -1


def test_the_interval_of_a_look_can_reach_beyond_the_range_too(tmp_path: Path) -> None:
    """100 matches on four dates: 80 upsets on one, and 20 expected results on the others."""
    folder = Folder(tmp_path / "small")
    folder.lock()
    history = [
        league_row(1 + 50 * day + group, group, date(2027, 2, 10 + day), "11-0")
        for day in range(6)
        for group in range(50)
    ]
    rows = [
        league_row(1001 + place, place % 50, START, "0-11")
        if place % 50 < 40
        else league_row(1001 + place, place % 50, START + timedelta(days=1 + place % 3), "11-0")
        for place in range(100)
    ]
    folder.count(MONDAYS[0], [*history, *rows])
    folder.monitor(resamples=200)
    [run] = read_monitoring(folder.store, 1)
    [look] = run.checkpoints
    assert look.low is not None and look.low < -1


def test_a_damaged_count_record_is_named_with_its_cycle(folder: Folder) -> None:
    (folder.root / "counts/cycle-01" / f"{MONDAYS[1]}.json").write_text("{}")
    with pytest.raises(RecordsError, match=r"count record 2 of cycle 1.*counts.cycle-01.*fields"):
        counts_to_monitor(folder.store, 1)


def test_a_checkpoint_that_an_earlier_count_had_is_refused(folder: Folder) -> None:
    edit(folder, MONDAYS[2], lambda record: record["checkpoints"][0].update(matches=100))
    with pytest.raises(RecordsError, match="2027-03-22"):
        read_monitoring(folder.store, 1)


def test_checkpoints_out_of_order_are_refused(folder: Folder) -> None:
    for day in MONDAYS[:2]:
        path_of(folder, day).unlink()
        (folder.root / "counts/cycle-01" / f"{day}.json").unlink()
    edit(folder, MONDAYS[2], lambda record: add_look(record, 100))
    with pytest.raises(RecordsError, match="2027-03-22"):
        read_monitoring(folder.store, 1)
    edit(folder, MONDAYS[2], lambda record: record["checkpoints"].reverse())
    assert [one.matches for one in read_monitoring(folder.store, 1)[0].checkpoints] == [100, 200]


def test_a_gap_is_refused(folder: Folder) -> None:
    path_of(folder, MONDAYS[1]).unlink()
    with pytest.raises(RecordsError, match="2027-03-22.*had no record yet"):
        read_monitoring(folder.store, 1)


def test_a_record_of_no_count_is_refused(folder: Folder) -> None:
    (folder.root / "counts/cycle-01" / f"{MONDAYS[3]}.json").unlink()
    with pytest.raises(RecordsError, match="2027-03-29"):
        read_monitoring(folder.store, 1)


def test_a_date_that_does_not_exist_is_refused(folder: Folder) -> None:
    source = path_of(folder, MONDAYS[3])
    source.rename(source.with_name("2027-02-30.json"))
    with pytest.raises(RecordsError, match="2027-02-30"):
        read_monitoring(folder.store, 1)


def test_a_record_of_a_count_after_the_stop_is_refused(folder: Folder) -> None:
    path = folder.root / "counts/cycle-01" / f"{MONDAYS[2]}.json"
    count = json.loads(path.read_bytes())
    count["stop"] = {
        "played_on": "2027-03-20",
        "reached": True,
        "set_on": "2027-03-22",
        "data_version": count["data_version"],
    }
    path.write_text(json.dumps(count))
    assert [run.run_date for run in counts_to_monitor(folder.store, 1)] == list(MONDAYS[:3])
    with pytest.raises(RecordsError, match="2027-03-29"):
        read_monitoring(folder.store, 1)


@pytest.mark.parametrize(
    "change", [{"cycle": 2}, {"run_at": "2027-03-08T09:00:00+00:00"}], ids=["cycle", "order"]
)
def test_counts_that_do_not_fit_together_are_refused(
    change: dict[str, object], folder: Folder
) -> None:
    path = folder.root / "counts/cycle-01" / f"{MONDAYS[1]}.json"
    path.write_text(json.dumps(json.loads(path.read_bytes()) | change))
    with pytest.raises(RecordsError, match="count"):
        counts_to_monitor(folder.store, 1)


# The folder.


def test_a_record_is_written_once_and_only_its_owner_can_read_it(tmp_path: Path) -> None:
    store = Records(tmp_path / "records")
    path = store.write_monitoring(1, MONDAYS[1], b"second")
    store.write_monitoring(1, MONDAYS[0], b"first")
    assert path == tmp_path / "records/monitoring/cycle-01/2027-03-15.json"
    assert list(store.monitoring(1).items()) == [(MONDAYS[0], b"first"), (MONDAYS[1], b"second")]
    assert store.monitoring(2) == {}
    with pytest.raises(ExistingRecordError):
        store.write_monitoring(1, MONDAYS[0], b"other")
    assert path_of(Folder(store.root), MONDAYS[0]).read_bytes() == b"first"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert sorted(one.name for one in path.parent.iterdir()) == [
        "2027-03-08.json",
        "2027-03-15.json",
    ]


def test_the_disk_holds_the_name_of_every_new_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flushed: set[Path] = set()
    monkeypatch.setattr(
        "os.fsync", lambda handle: flushed.add(Path(os.readlink(f"/proc/self/fd/{handle}")))
    )
    root = (tmp_path / "records").resolve()
    Records(root).write_monitoring(1, MONDAYS[0], b"first")
    assert {root, root / "monitoring", root / "monitoring/cycle-01"} <= flushed


@pytest.mark.parametrize("name", ["monitoring", "monitoring/cycle-01"])
def test_nothing_is_written_or_read_through_a_link_into_a_checkout(
    name: str, tmp_path: Path, no_flush: None
) -> None:
    checkout = tmp_path / "public"
    (checkout / "inside").mkdir(parents=True)
    git(checkout, "init", "-q")
    folder = Folder(tmp_path / "records")
    folder.lock()
    folder.count(MONDAYS[0], EVEN_HISTORY)
    link = folder.root / name
    link.parent.mkdir(exist_ok=True)
    link.symlink_to(checkout / "inside")
    with pytest.raises(PrivatePathError):
        folder.monitor()
    with pytest.raises(PrivatePathError):
        folder.store.write_monitoring(1, MONDAYS[0], b"record")
    with pytest.raises(PrivatePathError):
        folder.store.monitoring(1)
    assert list((checkout / "inside").iterdir()) == []


def test_the_matches_of_an_export_are_found_by_their_hash(folder: Folder) -> None:
    count = counts_to_monitor(folder.store, 1)[0]
    path = folder.export_file(count)
    data = path.read_bytes()
    wanted = (count.data_version, count.matches_sha256)
    assert folder.store.kept_matches(*wanted) == data
    path.write_bytes(data + b"\n")
    with pytest.raises(RecordsError, match="not the file") as refusal:
        folder.store.kept_matches(*wanted)
    assert not isinstance(refusal.value, MissingExportError)
    path.unlink()
    with pytest.raises(MissingExportError):
        folder.store.kept_matches(*wanted)


@pytest.mark.parametrize("name", ["exports", "the folder", "the file"])
def test_a_broken_link_to_an_export_is_no_deleted_one(
    name: str, folder: Folder, tmp_path: Path
) -> None:
    """A disk that is away for a moment looks like this."""
    count = counts_to_monitor(folder.store, 1)[0]
    file = folder.export_file(count)
    path = {"exports": folder.root / "exports", "the folder": file.parent, "the file": file}[name]
    disk = tmp_path / "disk"
    path.rename(disk)
    path.symlink_to(disk)
    wanted = (count.data_version, count.matches_sha256)
    assert folder.store.kept_matches(*wanted)
    disk.rename(tmp_path / "away")
    with pytest.raises(RecordsError, match="cannot be read") as refusal:
        folder.store.kept_matches(*wanted)
    assert not isinstance(refusal.value, MissingExportError)


def test_an_exports_folder_that_is_not_there_is_no_deleted_export(folder: Folder) -> None:
    count = counts_to_monitor(folder.store, 1)[0]
    (folder.root / "exports").rename(folder.root / "moved")
    with pytest.raises(RecordsError, match="cannot be read") as refusal:
        folder.store.kept_matches(count.data_version, count.matches_sha256)
    assert not isinstance(refusal.value, MissingExportError)


def test_a_missing_folder_or_file_of_an_export_is_a_deleted_one(folder: Folder) -> None:
    first, second = counts_to_monitor(folder.store, 1)[:2]
    folder.export_file(first).unlink()
    folder.export_file(second).unlink()
    folder.export_file(second).parent.rmdir()
    for count in (first, second):
        with pytest.raises(MissingExportError):
            folder.store.kept_matches(count.data_version, count.matches_sha256)


def test_an_export_under_another_data_version_is_refused(folder: Folder) -> None:
    count = counts_to_monitor(folder.store, 1)[0]
    path = folder.export_file(count)
    other = folder.root / "exports" / ("e" * 12) / "matches.csv"
    other.parent.mkdir()
    other.write_bytes(path.read_bytes())
    with pytest.raises(RecordsError, match="data version"):
        folder.store.kept_matches("e" * 12, count.matches_sha256)


def test_an_export_behind_a_link_into_a_checkout_is_not_read(
    folder: Folder, tmp_path: Path
) -> None:
    count = counts_to_monitor(folder.store, 1)[0]
    checkout = tmp_path / "public"
    checkout.mkdir()
    git(checkout, "init", "-q")
    exports = folder.root / "exports"
    exports.rename(checkout / "exports")
    exports.symlink_to(checkout / "exports")
    with pytest.raises(PrivatePathError):
        folder.store.kept_matches(count.data_version, count.matches_sha256)
