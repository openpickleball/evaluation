# SPDX-License-Identifier: AGPL-3.0-or-later
"""The players' own estimates belong to their export: they are kept with it and go with it."""

import os
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import csv_bytes, match_row, player
from lock_repo import FakeClock
from open_evaluation.estimates import estimates_csv
from open_evaluation.held_exports import read_held
from open_evaluation.paths import PrivatePathError
from open_evaluation.records import (
    Export,
    MissingExportError,
    Records,
    RecordsError,
    read_export,
    read_scoring_export,
)
from open_evaluation.retention import month_limit
from open_evaluation.run_record import RunRecord
from open_evaluation.score_export import check_same_export
from open_evaluation.score_sources import ScoreError
from open_evaluation.typed_json import decode, encode
from retention_repo import LATER, SCORED, SCORING, Kept, run_command
from score_repo import DUE, ScorePlace, add_third_lock
from test_base_of_each_window import all_windows, counted, expected
from test_retention import cycle_two_is_over, kept, kept_template
from test_run_record import RUN
from test_times_of_deleted_exports import (
    LATE_RUN,
    delete,
    export_of_third,
    publish,
    score_first_late,
    third_text,
    version,
)

__all__ = ["kept", "kept_template"]  # fixtures

MATCHES, COUNTS = csv_bytes(match_row(1)), b"counts"
ESTIMATES = estimates_csv({player(1): 3.5})
OTHERS = estimates_csv({player(1): 4.5})
WITHOUT = Export(MATCHES, COUNTS)
WITH = replace(WITHOUT, estimates=ESTIMATES)
OTHER = replace(WITHOUT, estimates=OTHERS)


def named(export: Export) -> str:
    return f"estimates-{export.estimates_sha256[:12]}.csv"


def run_on(export: Export, **changes: object) -> RunRecord:
    return replace(
        RUN,
        data_version=export.data_version,
        matches_sha256=export.matches_sha256,
        counts_sha256=export.counts_sha256,
        estimates_sha256=export.estimates_sha256,
        **changes,
    )


# Reading an export


@pytest.fixture
def data(tmp_path: Path) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "matches.csv").write_bytes(MATCHES)
    (folder / "window_counts.json").write_bytes(COUNTS)
    (folder / "estimates.csv").write_bytes(ESTIMATES)
    return folder


def test_a_scoring_export_is_read_with_its_estimates(data: Path) -> None:
    assert read_scoring_export(data) == WITH
    (data / "estimates.csv").unlink()
    export = read_scoring_export(data)
    assert export == WITHOUT
    assert (export.estimates, export.estimates_sha256) == (None, None)


def test_the_other_commands_never_see_the_estimates(data: Path) -> None:
    assert read_export(data) == Export(MATCHES)


def test_a_broken_link_is_not_taken_for_no_file(data: Path) -> None:
    (data / "estimates.csv").unlink()
    (data / "estimates.csv").symlink_to(data / "gone")
    with pytest.raises(FileNotFoundError):
        read_scoring_export(data)


def test_its_path_is_checked_before_any_file_is_read(
    data: Path, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (data / "estimates.csv").rename(repo / "estimates.csv")
    (data / "estimates.csv").symlink_to(repo / "estimates.csv")
    monkeypatch.setattr(Path, "read_bytes", lambda path: pytest.fail(f"{path} was read"))
    with pytest.raises(PrivatePathError):
        read_scoring_export(data)


# Keeping it


@pytest.fixture
def records(tmp_path: Path, no_flush: None) -> Records:
    return Records(tmp_path / "records")


def test_each_file_of_estimates_is_kept_beside_the_same_matches(records: Records) -> None:
    for export in (WITH, WITH, OTHER, WITHOUT):
        records.keep_export(export)
    names = {"matches.csv", named(WITH), named(OTHER)}
    kept = records.exports()[WITH.data_version]
    assert names < kept and len(kept) == 4
    for export in (WITH, OTHER, WITHOUT):
        assert run_on(export).kept_export(records) == export


def test_a_run_is_only_of_the_export_with_its_estimates() -> None:
    exports = (WITH, OTHER, WITHOUT)
    for one in exports:
        assert [run_on(one).is_of(other) for other in exports] == [one is o for o in exports]


def test_a_run_without_estimates_says_so_in_its_record() -> None:
    assert decode(RunRecord, encode(run_on(WITHOUT))).estimates_sha256 is None
    assert decode(RunRecord, encode(run_on(WITH))) == run_on(WITH)


def test_lost_and_changed_estimates_are_refused(records: Records) -> None:
    records.keep_export(WITH)
    path = records.export_folder(WITH.data_version) / named(WITH)
    path.write_bytes(OTHERS)
    hashes = (WITH.data_version, WITH.matches_sha256, WITH.counts_sha256, WITH.estimates_sha256)
    for read in (records.kept_export, records.kept_files):
        with pytest.raises(RecordsError, match=f"{path.name} is not the file"):
            read(*hashes)
    path.unlink()
    with pytest.raises(MissingExportError, match=f"{path.name} is not there"):
        records.kept_export(*hashes)
    assert records.kept_files(*hashes) == MATCHES


@pytest.mark.parametrize(
    ("first", "now", "says"),
    [
        (WITH, WITHOUT, f"{named(WITH)} as estimates.csv"),
        (WITH, OTHER, f"{named(WITH)} as estimates.csv"),
        (WITHOUT, WITH, "had no estimates.csv, so leave that file out"),
    ],
)
def test_a_cycle_keeps_the_estimates_of_its_first_run(
    first: Export, now: Export, says: str, records: Records
) -> None:
    records.keep_export(first)
    runs = {1: run_on(first)}
    check_same_export(records, runs, first)
    with pytest.raises(ScoreError, match="another export") as refused:
        check_same_export(records, runs, now)
    assert says in str(refused.value)


def test_an_export_without_its_estimates_is_not_whole(records: Records) -> None:
    records.keep_export(WITH)
    records.add_run(1, encode(run_on(WITH)))
    assert read_held(records).missing == ()
    (records.export_folder(WITH.data_version) / named(WITH)).unlink()
    [problem] = read_held(records).missing
    assert named(WITH) in problem and "run 1 of cycle 1" in problem


# Deleting it. The template has a scored cycle 1, whose export has no estimates.


SCORED_WITH = replace(SCORING, estimates=ESTIMATES)
SCORED_WITH_OTHERS = replace(SCORING, estimates=OTHERS)


def scored_with(kept: Kept, *exports: Export) -> None:
    """Have further runs of cycle 1 read these exports, and the 90 days of the cycle be over."""
    for number, export in enumerate(exports, start=1):
        kept.run(1, export, SCORED, kind="deviation", reason="Why.", deviation_number=number)
    kept.written_on(SCORING, SCORED)
    cycle_two_is_over(kept)


def files_of(kept: Kept) -> set[str]:
    return set(kept.store.exports().get(SCORING.data_version, ()))


@pytest.mark.parametrize("exports", [(SCORED_WITH,), (SCORED_WITH, SCORED_WITH_OTHERS)])
def test_the_estimates_go_with_their_export(exports: tuple[Export, ...], kept: Kept) -> None:
    scored_with(kept, *exports)
    names = {named(one) for one in exports}
    assert names < files_of(kept)
    [due] = [one for one in kept.read(LATER).due if one.data_version == SCORING.data_version]
    assert {f"exports/{SCORING.data_version}/{name}" for name in names} < set(due.files)
    assert due.files[-1].endswith("/matches.csv")
    assert run_command(kept, LATER, "--delete") == 0
    assert files_of(kept) == set()
    assert not list(kept.store.root.rglob("estimates*"))


@pytest.mark.parametrize("last", ["estimates-", "window_counts-"])
def test_a_deletion_that_stopped_is_finished_with_the_estimates(
    last: str, kept: Kept, monkeypatch: pytest.MonkeyPatch
) -> None:
    scored_with(kept, SCORED_WITH)
    [due] = [one for one in kept.read(LATER).due if one.data_version == SCORING.data_version]
    real = Path.unlink

    def stop(path: Path, missing_ok: bool = False) -> None:
        real(path, missing_ok)
        if path.name.startswith(last):
            raise KeyboardInterrupt

    with monkeypatch.context() as patch, pytest.raises(KeyboardInterrupt):
        patch.setattr(Path, "unlink", stop)
        kept.store.delete_export(due)
    assert named(SCORED_WITH) not in files_of(kept) and "matches.csv" in files_of(kept)
    [again] = [one for one in kept.read(LATER).due if one.data_version == SCORING.data_version]
    assert again.first_day == due.first_day
    assert run_command(kept, LATER, "--delete") == 0
    assert files_of(kept) == set()


def test_estimates_that_no_run_names_stay_until_18_months(kept: Kept) -> None:
    """A run may be missing here, as with the counts."""
    scored_with(kept)
    folder = kept.store.export_folder(SCORING.data_version)
    path = folder / named(SCORED_WITH)
    path.write_bytes(ESTIMATES)
    moment = (kept.store.export_folder(SCORING.data_version) / "matches.csv").stat().st_mtime
    os.utime(path, (moment, moment))
    [why] = [one.reason for one in kept.read(LATER).kept if one.data_version == folder.name]
    assert why == f"no score run names its {path.name}, so a run may be missing here"
    end = month_limit(SCORED - timedelta(days=1))
    [due] = [one for one in kept.read(end).due if one.data_version == folder.name]
    assert due.rule == "eighteen-months"
    assert f"exports/{folder.name}/{path.name}" in due.files


# The time of a deleted export


def test_estimates_do_not_blur_the_time_of_a_deleted_export(scoring: ScorePlace) -> None:
    """The counts say when an export was made, so more estimates beside them change nothing."""
    (scoring.data / "estimates.csv").write_bytes(ESTIMATES)
    score_first_late(scoring)
    first = version(scoring)
    assert any(name.startswith("estimates-") for name in scoring.store.exports()[first])
    add_third_lock(scoring)
    (scoring.data / "estimates.csv").unlink()
    second = all_windows(scoring)
    publish(scoring, scoring.score(2, clock=FakeClock(LATE_RUN + timedelta(days=1))).commit, 2)
    now = export_of_third(scoring)
    delete(scoring, first, DUE.date())
    text = third_text(scoring)
    assert counted(text) == expected(now, {1: (2, second), 2: (2, second)})
