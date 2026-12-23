# SPDX-License-Identifier: AGPL-3.0-or-later
from datetime import date

import pytest

from conftest import csv_bytes, match_id, withheld_row
from open_evaluation.dataset import InputError
from open_evaluation.withheld import ChainState, WithheldMatch, parse_withheld


def test_rows_are_read() -> None:
    data = csv_bytes(withheld_row(1, 1), withheld_row(2, 1))
    assert parse_withheld(data, set()) == [
        WithheldMatch(match_id(1), date(2027, 3, 14), match_id(1), ChainState.DISPUTED),
        WithheldMatch(match_id(2), date(2027, 3, 14), match_id(1), ChainState.DISPUTED),
    ]


@pytest.mark.parametrize(
    "state",
    [
        "held_duplicate",
        "pending",
        "disputed",
        "duplicate_voided",
        "dispute_expired",
        "moderator_voided",
        "organizer_voided",
        "voided_other",
    ],
)
def test_every_state_is_accepted(state: str) -> None:
    (row,) = parse_withheld(csv_bytes(withheld_row(1, 1, status_at_export=state)), set())
    assert row.status_at_export == state


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"played_on": "14/03/2027"}, "played_on must be a date written YYYY-MM-DD"),
        ({"chain_id": ""}, "chain_id must be a match code"),
        (
            {"chain_id": match_id(9)},
            "chain_id must be the match_id of the first match of a chain in this file",
        ),
        (
            {"chain_id": match_id(3)},
            "chain_id must be the match_id of the first match of a chain in this file",
        ),
        (
            {"status_at_export": "counted"},
            "status_at_export must be one of held_duplicate, pending, disputed, "
            "duplicate_voided, dispute_expired, moderator_voided, organizer_voided, voided_other",
        ),
        (
            {"status_at_export": "pending"},
            "status_at_export must be the same on every row of a chain",
        ),
        ({"match_id": match_id(1)}, "match_id appears more than once"),
        ({"match_id": match_id(8)}, "match_id is also in matches.csv"),
    ],
)
def test_a_bad_row_is_named(changes: dict[str, str], reason: str) -> None:
    rows = (withheld_row(1, 1), withheld_row(2, 1, **changes), withheld_row(3, 1))
    with pytest.raises(InputError) as error:
        parse_withheld(csv_bytes(*rows), {match_id(8)})
    named = changes.get("match_id", match_id(2))
    assert str(error.value) == f"withheld.csv: match {named}: {reason}"


def test_a_wrong_header_is_an_error() -> None:
    with pytest.raises(InputError) as error:
        parse_withheld(b"match_id\n", set())
    assert str(error.value) == (
        "withheld.csv: line 1: the header must be the 4 columns of METHOD.md section 2, in order"
    )


NO_START = "chain_id must be the match_id of the first match of a chain in this file"


def error_for(data: bytes) -> str:
    with pytest.raises(InputError) as error:
        parse_withheld(data, set())
    return str(error.value)


def test_a_chain_without_a_start_is_named_before_a_later_bad_row() -> None:
    data = csv_bytes(withheld_row(1, 9), withheld_row(2, 2, played_on="x"))
    assert error_for(data) == f"withheld.csv: match {match_id(1)}: {NO_START}"


def test_a_correction_can_come_before_the_start_of_its_chain() -> None:
    rows = parse_withheld(csv_bytes(withheld_row(2, 1), withheld_row(1, 1)), set())
    assert [row.match_id for row in rows] == [match_id(2), match_id(1)]


@pytest.mark.parametrize("cells", [1, 2, 3, 5])
def test_a_good_row_is_not_blamed_when_the_start_of_its_chain_has_the_wrong_cells(
    cells: int,
) -> None:
    start = [*withheld_row(1, 1).values(), "extra"][:cells]
    data = csv_bytes(withheld_row(2, 1)) + ",".join(start).encode() + b"\n"
    assert error_for(data) == f"withheld.csv: match {match_id(1)}: the row must have 4 cells"


def test_a_good_row_is_not_blamed_when_the_start_of_its_chain_cannot_be_reached() -> None:
    start = csv_bytes(withheld_row(1, 1)).split(b"\n")[1]
    data = csv_bytes(withheld_row(2, 1)) + b'"a"b,c\n' + start + b"\n"
    assert error_for(data) == "withheld.csv: line 3: the file is not valid CSV"


def test_an_error_of_the_file_is_not_hidden_by_a_chain_without_a_start() -> None:
    data = csv_bytes(withheld_row(1, 9))
    assert "the header must be" in error_for(data.replace(b"chain_id", b"chain"))
    assert error_for(data + b"\xff\n") == "withheld.csv: line 3: the file must be UTF-8"
