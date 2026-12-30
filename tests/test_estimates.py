# SPDX-License-Identifier: AGPL-3.0-or-later
"""estimates.csv follows METHOD.md section 2, and a message about it holds no code and no value."""

from pathlib import Path

import pytest

from conftest import csv_bytes, match_row, player
from open_evaluation.cli import main
from open_evaluation.dataset import InputError
from open_evaluation.estimates import EstimatesError, estimates_csv, parse_estimates
from open_evaluation.paths import PrivatePathError
from open_evaluation.validate import validate

HEADER = "player,estimated_rating\n"
PLAYERS = {player(number) for number in range(1, 5)}
UNKNOWN = player(9)


def parsed(text: str) -> dict[str, float]:
    return parse_estimates(text.encode(), PLAYERS)


def test_each_player_has_the_estimate_of_its_row() -> None:
    text = f"{HEADER}{player(2)},2.00\n{player(1)},8.00\n{player(3)},3.75\n"
    assert parsed(text) == {player(2): 2.0, player(1): 8.0, player(3): 3.75}


def test_a_file_with_only_its_header_row_is_valid() -> None:
    assert parsed(HEADER) == {}


ROW = f"{player(1)},3.50\n"
VALUE = "line 3: estimated_rating must be 2.00 to 8.00, with exactly two decimals"


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("", "line 1: the header must be player,estimated_rating"),
        (ROW, "line 1: the header must be player,estimated_rating"),
        (f"estimated_rating,player\n3.50,{player(1)}\n", "line 1: the header must be"),
        (f"\ufeff{HEADER}", "line 1: the header must be"),
        (f"{HEADER}{ROW}{player(2)}\n", "line 3: the row must have 2 cells"),
        (f"{HEADER}{ROW}{player(2)},3.50,x\n", "line 3: the row must have 2 cells"),
        (f"{HEADER}{ROW}\n", "line 3: the row must have 2 cells"),
        (f"{HEADER}{ROW}{UNKNOWN},3.50\n", "line 3: player must be a player code of matches.csv"),
        (f"{HEADER}{ROW}{ROW}", "line 3: player appears more than once"),
        (f'{HEADER}{ROW}"{player(2)},3.50\n', "line 3: the file is not valid CSV"),
        *(
            (f"{HEADER}{ROW}{player(2)},{value}\n", VALUE)
            for value in (
                *("", "3.5", "3", "3.500", "1.99", "8.01", "9.00", "-3.50", "+3.50", " 3.50"),
                *("03.50", "nan", "\u0663.50", "3.5\u0660"),
            )
        ),
    ],
)
def test_the_first_broken_rule_is_named_by_its_line(text: str, problem: str) -> None:
    with pytest.raises(EstimatesError) as refused:
        parsed(text)
    message = str(refused.value)
    assert message.startswith(f"estimates.csv: {problem}")
    assert "Export again" in message and "leave the file out" in message
    assert "P-TEST" not in message
    assert not any(cell in message for cell in ("3.50", "1.99", "8.01", "9.00"))


def test_a_file_that_is_not_utf_8_is_refused() -> None:
    with pytest.raises(EstimatesError, match="line 2: the file must be UTF-8"):
        parse_estimates(HEADER.encode() + b"\xff,3.50\n", PLAYERS)


def test_it_is_no_unreadable_export() -> None:
    """A score logs an InputError as an unreadable export, which allows a deviation."""
    assert not issubclass(EstimatesError, InputError)
    assert EstimatesError.exit_code == 1


def test_what_is_written_is_read_back() -> None:
    estimates = {player(2): 4.0, player(1): 2.55}
    data = estimates_csv(estimates)
    assert data.decode() == f"{HEADER}{player(1)},2.55\n{player(2)},4.00\n"
    assert parse_estimates(data, PLAYERS) == estimates
    assert estimates_csv({}).decode() == HEADER


@pytest.fixture
def data(tmp_path: Path) -> Path:
    """A data folder with one match."""
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "matches.csv").write_bytes(csv_bytes(match_row(1)))
    return folder


@pytest.mark.parametrize(
    ("estimates", "line"),
    [
        (None, "estimates: no estimates.csv"),
        ({}, "estimates: 0"),
        ({player(1): 3.5, player(2): 4.25}, "estimates: 2"),
    ],
)
def test_validate_says_how_many_estimates_there_are(
    estimates: dict[str, float] | None,
    line: str,
    data: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    if estimates is not None:
        (data / "estimates.csv").write_bytes(estimates_csv(estimates))
    assert validate(data).estimates == (None if estimates is None else len(estimates))
    assert main(["validate", "--data", str(data)]) == 0
    output = capsys.readouterr().out
    assert line in output.splitlines()
    assert "P-TEST" not in output


def test_validate_names_a_broken_rule_without_a_code(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (data / "estimates.csv").write_text(f"{HEADER}{UNKNOWN},3.50\n")
    assert main(["validate", "--data", str(data)]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert "estimates.csv: line 2: player must be" in output.err
    assert UNKNOWN not in output.err


def test_validate_takes_no_broken_link_for_no_file(data: Path) -> None:
    (data / "estimates.csv").symlink_to(data / "nowhere.csv")
    assert main(["validate", "--data", str(data)]) == 2


def test_validate_reads_no_estimates_inside_a_checkout(data: Path, repo: Path) -> None:
    (repo / "estimates.csv").write_text(HEADER)
    (data / "estimates.csv").symlink_to(repo / "estimates.csv")
    with pytest.raises(PrivatePathError):
        validate(data)
