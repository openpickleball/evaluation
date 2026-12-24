# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the private log says about one run of a score, and the export that a cycle keeps."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from conftest import csv_bytes, match_row, withheld_row
from open_evaluation.records import Export, Records, RecordsError, open_records
from open_evaluation.release import Release
from open_evaluation.run_record import RunRecord, first_scoring_run, read_run_records
from open_evaluation.score_record import ScoreRecordError, check_release
from open_evaluation.typed_json import JsonError, encode

EXPORT = Export(csv_bytes(match_row(1)), csv_bytes(withheld_row(2, 2)), b"{}\n")
RUN = RunRecord(
    kind="submitters",
    started_at=datetime(2027, 4, 13, 13, tzinfo=UTC),
    reason=None,
    deviation_number=None,
    commit="4" * 40,
    package_version="0.1.0",
    package_sha256="5" * 64,
    data_version=EXPORT.data_version,
    matches_sha256=EXPORT.matches_sha256,
    withheld_sha256=EXPORT.withheld_sha256,
    counts_sha256=EXPORT.counts_sha256,
    submitter_check=None,
    resamples=None,
)


@pytest.fixture
def records(tmp_path: Path) -> Records:
    (tmp_path / "data").mkdir()
    return open_records(tmp_path / "records", tmp_path / "data")


def test_a_logged_run_is_read_back_as_it_was(records: Records) -> None:
    second = replace(RUN, kind="deviation", reason="Why.", deviation_number=1)
    for run in (RUN, second):
        records.add_run(3, encode(run))
    assert read_run_records(records, 3) == {1: RUN, 2: second}
    assert read_run_records(records, 4) == {}


def test_a_run_record_that_cannot_be_read_is_an_error(records: Records) -> None:
    records.add_run(3, b"{}")
    with pytest.raises(JsonError):
        read_run_records(records, 3)


def test_the_export_of_a_run_is_the_kept_one(records: Records) -> None:
    records.keep_export(EXPORT)
    assert RUN.is_of(EXPORT)
    assert RUN.kept_export(records) == EXPORT
    for changed in (
        replace(EXPORT, matches=b"x"),
        replace(EXPORT, withheld=b"x"),
        replace(EXPORT, counts=b"x"),
    ):
        assert not RUN.is_of(changed)
        with pytest.raises(RecordsError):
            changed_run = replace(
                RUN,
                matches_sha256=changed.matches_sha256,
                withheld_sha256=changed.withheld_sha256,
                counts_sha256=changed.counts_sha256,
            )
            changed_run.kept_export(records)


def test_a_cycle_was_scored_on_its_first_locked_run_or_else_its_first_run() -> None:
    locked = replace(RUN, kind="locked", submitter_check="found")
    deviation = replace(RUN, kind="deviation", reason="Why.", deviation_number=1)
    assert first_scoring_run({}) is None
    assert first_scoring_run({1: deviation, 2: RUN}) is deviation
    assert first_scoring_run({1: deviation, 2: locked, 3: replace(locked, reason="x")}) is locked


def test_the_files_of_a_run_are_flushed_to_the_disk(
    records: Records, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = records.add_run(1, b"first")
    records.write_run_file(1, run, "report/report.md", b"public")
    flushed = []
    monkeypatch.setattr("open_evaluation.records._flush", lambda path: flushed.append(path.name))
    records.flush_run(1, run)
    assert {"report.md", "report", "run-1"} <= set(flushed)


@pytest.mark.parametrize("version", ["", "1.0 beta", "x" * 65, "`1.0`"])
def test_a_release_that_a_score_record_cannot_name_is_found_on_its_own(version: str) -> None:
    release = Release("1.0.0", "4" * 64, "v1", "5" * 16)
    check_release("ship", release)
    with pytest.raises(ScoreRecordError, match="ship.engine_version"):
        check_release("ship", replace(release, engine_version=version))
