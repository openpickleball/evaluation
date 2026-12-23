# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read withheld.csv: the matches of chains that were once confirmed and do not count."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from .codes import is_match
from .dataset import CellError, InputError, choose, members, parse_date, parse_rows

WITHHELD_FILE = "withheld.csv"
COLUMNS = ("match_id", "played_on", "chain_id", "status_at_export")


class ChainState(StrEnum):
    """The state of a withheld chain at export."""

    HELD_DUPLICATE = "held_duplicate"
    PENDING = "pending"
    DISPUTED = "disputed"
    DUPLICATE_VOIDED = "duplicate_voided"
    DISPUTE_EXPIRED = "dispute_expired"
    MODERATOR_VOIDED = "moderator_voided"
    ORGANIZER_VOIDED = "organizer_voided"
    VOIDED_OTHER = "voided_other"


@dataclass(frozen=True)
class WithheldMatch:
    """One row of withheld.csv."""

    match_id: str
    played_on: date
    chain_id: str
    status_at_export: ChainState


def parse_withheld(data: bytes, counted: Collection[str]) -> list[WithheldMatch]:
    """The rows of a withheld.csv with these bytes, in file order.

    counted holds the match_ids of matches.csv, which cannot also be withheld.
    """
    states: dict[str, ChainState] = {}

    def parse_row(row: Mapping[str, str]) -> WithheldMatch:
        if row["match_id"] in counted:
            raise CellError("match_id is also in matches.csv")
        if not is_match(row["chain_id"]):
            raise CellError("chain_id must be a match code")
        match = WithheldMatch(
            match_id=row["match_id"],
            played_on=parse_date("played_on", row["played_on"]),
            chain_id=row["chain_id"],
            status_at_export=choose(
                "status_at_export", row["status_at_export"], members(ChainState)
            ),
        )
        if states.setdefault(match.chain_id, match.status_at_export) != match.status_at_export:
            raise CellError("status_at_export must be the same on every row of a chain")
        return match

    rows = parse_rows(data, WITHHELD_FILE, COLUMNS, parse_row)
    first_matches = {row.match_id for row in rows if row.match_id == row.chain_id}
    for row in rows:
        if row.chain_id not in first_matches:
            reason = "chain_id must be the match_id of the first match of a chain in this file"
            raise InputError(row.match_id, reason, file=WITHHELD_FILE)
    return rows
