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
