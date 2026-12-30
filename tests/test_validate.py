# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from conftest import csv_bytes, match_id, match_row, player
from export_rows import counts_json
from open_evaluation.cli import main
from open_evaluation.records import Export
from open_evaluation.validate import InputSummary, validate
from open_evaluation.window_counts import parse_counts


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """A data folder with three matches."""
    folder = tmp_path / "data"
    folder.mkdir()
    singles = {
        "rating_format": "singles",
        "team_a": player(1),
        "team_b": player(9),
        "confirmed_teams": "",
    }
    rows = [
        match_row(1, played_on="2027-03-10"),
        match_row(2),
        match_row(3, played_on="2027-04-02", match_type="league", **singles),
    ]
    (folder / "matches.csv").write_bytes(csv_bytes(*rows))
    return folder


def add_counts(data: Path) -> bytes:
    """Give the export its chain counts, two withheld chains among them."""
    matches = (data / "matches.csv").read_bytes()
    window = (date(2027, 3, 2), date(2027, 3, 31))
    counts = counts_json(
        matches,
        window,
        datetime(2027, 5, 1, 12, tzinfo=UTC),
        withheld={"pending": 1, "disputed": 1},
    )
    (data / "window_counts.json").write_bytes(counts)
    return counts


def test_summary_counts_the_input(data: Path) -> None:
    counts = add_counts(data)
    matches = (data / "matches.csv").read_bytes()
    assert validate(data) == InputSummary(
        data_version=hashlib.sha256(matches).hexdigest()[:12],
        matches=3,
        players=5,
        first_day=date(2027, 3, 10),
        last_day=date(2027, 4, 2),
        by_rating_format={"singles": 1, "doubles": 2},
        by_match_type={"league": 1, "self_reported": 2},
        chains=parse_counts(counts, Export(matches)),
        estimates=None,
    )


def test_command_prints_the_counts_and_no_codes(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    add_counts(data)
    version = hashlib.sha256((data / "matches.csv").read_bytes()).hexdigest()[:12]
    assert main(["validate", "--data", str(data)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "matches: 3",
        "players: 5",
        "dates: 2027-03-10 to 2027-04-02",
        "rating formats: singles 1, doubles 2",
        "match types: league 1, self_reported 2",
        "window: 2027-03-02 to 2027-03-31",
        "withheld chains: 2",
        "unconfirmed chains: 0",
        "corrected chains: 0",
        "disputed chains: 0",
        "overdue matches: 0",
        "estimates: no estimates.csv",
        f"data_version: {version}",
    ]


def test_command_says_when_there_are_no_chain_counts(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["validate", "--data", str(data)]) == 0
    assert "chain counts: no window_counts.json" in capsys.readouterr().out.splitlines()


def test_a_file_with_no_rows_is_valid(data: Path, capsys: pytest.CaptureFixture[str]) -> None:
    header = (data / "matches.csv").read_bytes().split(b"\n")[0]
    (data / "matches.csv").write_bytes(header + b"\n")
    assert main(["validate", "--data", str(data)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[:3] == ["matches: 0", "players: 0", "dates: none"]


def test_command_names_the_first_bad_row(data: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (data / "matches.csv").write_bytes(csv_bytes(match_row(1), match_row(2, cap="11")))
    assert main(["validate", "--data", str(data)]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == (
        f"open-eval: matches.csv: match {match_id(2)}: cap must be empty or a whole number "
        "above points_to, with at most 5 digits\n"
    )


def test_a_missing_file_is_a_one_line_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["validate", "--data", str(tmp_path)]) == 2
    error = capsys.readouterr().err
    assert "matches.csv" in error
    assert error.count("\n") == 1


def test_a_broken_link_of_the_counts_is_not_taken_for_no_file(data: Path) -> None:
    (data / "window_counts.json").symlink_to(data / "nowhere.json")
    assert main(["validate", "--data", str(data)]) == 2
