# SPDX-License-Identifier: AGPL-3.0-or-later
"""The chain counts of an export, which window_counts.json alone gives."""

import json
from dataclasses import fields
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from export_rows import counts_json, export_csv, export_row
from open_evaluation.cli import main
from open_evaluation.count import CountRun
from open_evaluation.lock_record import LockRecord
from open_evaluation.records import Export, Records, RecordsError, read_export, read_scoring_export
from open_evaluation.run_record import RunRecord
from open_evaluation.validate import validate
from open_evaluation.window_counts import (
    UnreadableCountsError,
    WindowCountsError,
    check_disputed,
    parse_counts,
    parse_window_counts,
)

MATCHES = export_csv(export_row(1), export_row(2, played_on="2027-03-15", sequence="0"))
EXPORT = Export(MATCHES)
WINDOW = (date(2027, 3, 2), date(2027, 3, 15))
DUE = datetime(2027, 4, 16, 12, 0, 3, 250000, tzinfo=UTC)
FULL = counts_json(
    MATCHES,
    WINDOW,
    DUE,
    unconfirmed=[("disputed", "user", False, 2), ("pending", "app", True, 1)],
    corrected=4,
    disputed={"disputed": 3, "dispute_expired": 1},
    withheld={"disputed": 1, "dispute_expired": 1, "held_duplicate": 5},
)


def changed(**changes: object) -> bytes:
    return json.dumps(json.loads(FULL) | changes).encode()


def without(name: str) -> bytes:
    return json.dumps({key: one for key, one in json.loads(FULL).items() if key != name}).encode()


@pytest.fixture
def data(tmp_path: Path) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "matches.csv").write_bytes(MATCHES)
    (folder / "window_counts.json").write_bytes(FULL)
    return folder


def test_the_file_of_the_backend_is_read() -> None:
    counts = parse_window_counts(FULL, EXPORT, *WINDOW)
    assert counts.withheld_sha256 is None
    assert {one.state: one.chains for one in counts.withheld_window_chains} == {
        "disputed": 1,
        "dispute_expired": 1,
        "held_duplicate": 5,
    }
    check_disputed(counts)


def test_the_hash_of_another_file_is_refused() -> None:
    for sha256 in ("c" * 64, ""):
        with pytest.raises(WindowCountsError, match="withheld_sha256 must be null") as error:
            parse_window_counts(changed(withheld_sha256=sha256), EXPORT, *WINDOW)
        # Newer code could not read it either, so it opens no way to a deviation.
        assert not isinstance(error.value, UnreadableCountsError)


@pytest.mark.parametrize("name", ["withheld_window_chains", "withheld_sha256"])
def test_both_fields_have_to_be_there(name: str) -> None:
    with pytest.raises(WindowCountsError, match=f"exactly these fields: .*{name}"):
        parse_window_counts(without(name), EXPORT, *WINDOW)


def test_a_disputed_chain_is_withheld_or_unconfirmed_state_by_state() -> None:
    # Two unconfirmed and one withheld chain are disputed, and one more is in another state.
    for state, many in (("disputed", 4), ("held_duplicate", 6), ("moderator_voided", 1)):
        counts = parse_window_counts(
            changed(disputed_window_chains=[{"state": state, "chains": many}]), EXPORT, *WINDOW
        )
        with pytest.raises(WindowCountsError, match=f"with the state {state}"):
            check_disputed(counts)
        fewer = [{"state": state, "chains": many - 1}] if many > 1 else []
        check_disputed(parse_window_counts(changed(disputed_window_chains=fewer), EXPORT, *WINDOW))


def test_the_counts_are_read_without_a_window() -> None:
    assert parse_counts(FULL, EXPORT) == parse_window_counts(FULL, EXPORT, *WINDOW)
    for data in (
        changed(matches_sha256="a" * 64),
        changed(corrected_window_chains=-1),
        changed(expiry_runs=["2027-04-16T13:00:00+00:00"]),
        changed(window_start="2027-03-16"),
        changed(format=2),
        b"{",
    ):
        with pytest.raises(WindowCountsError):
            parse_counts(data, EXPORT)


@pytest.mark.parametrize("record", [LockRecord, CountRun, RunRecord])
def test_no_record_has_a_hash_of_withheld_matches(record: type) -> None:
    assert [field.name for field in fields(record) if "withheld" in field.name] == []


def test_a_file_of_withheld_matches_is_not_read_and_not_kept(data: Path, tmp_path: Path) -> None:
    (data / "withheld.csv").write_text("not a table \x00")
    assert read_export(data) == EXPORT
    export = read_scoring_export(data)
    store = Records(tmp_path / "records")
    store.keep_export(export)
    assert store.exports() == {
        export.data_version: {"matches.csv", f"window_counts-{export.counts_sha256[:12]}.json"}
    }
    assert store.kept_export(export.data_version, export.matches_sha256, None) == EXPORT
    assert (
        store.kept_export(export.data_version, export.matches_sha256, export.counts_sha256)
        == export
    )
    assert validate(data).matches == 2


def test_a_scoring_export_needs_its_counts(data: Path) -> None:
    (data / "window_counts.json").unlink()
    with pytest.raises(RecordsError, match="has no window_counts.json"):
        read_scoring_export(data)


def test_validate_prints_the_counts_of_both_files(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["validate", "--data", str(data)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "matches: 2",
        "players: 4",
        "dates: 2027-03-14 to 2027-03-15",
        "rating formats: doubles 2",
        "match types: self_reported 2",
        "window: 2027-03-02 to 2027-03-15",
        "withheld chains: 7",
        "unconfirmed chains: 3",
        "corrected chains: 4",
        "disputed chains: 4",
        "overdue matches: 0",
        "estimates: no estimates.csv",
        f"data_version: {EXPORT.data_version}",
    ]


def test_validate_takes_an_export_without_counts(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (data / "window_counts.json").unlink()
    assert main(["validate", "--data", str(data)]) == 0
    assert "chain counts: no window_counts.json" in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize(
    "counts",
    [
        changed(withheld_sha256="c" * 64),
        changed(matches_sha256="a" * 64),
        changed(disputed_window_chains=[{"state": "voided_other", "chains": 1}]),
        without("withheld_window_chains"),
    ],
)
def test_validate_checks_the_counts(
    counts: bytes, data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (data / "window_counts.json").write_bytes(counts)
    assert main(["validate", "--data", str(data)]) != 0
    shown = capsys.readouterr()
    assert shown.out == ""
    assert "window_counts.json" in shown.err


def test_a_broken_link_is_no_export_without_counts(data: Path, tmp_path: Path) -> None:
    (data / "window_counts.json").unlink()
    (data / "window_counts.json").symlink_to(tmp_path / "gone")
    assert main(["validate", "--data", str(data)]) == 2
