# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read withheld.csv: the matches of chains that were once confirmed and do not count."""

import csv
import io
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from .codes import is_match
from .dataset import CellError, choose, members, parse_date, parse_rows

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
    starts = _chain_starts(data)
    states: dict[str, ChainState] = {}

    def parse_row(row: Mapping[str, str]) -> WithheldMatch:
        if row["match_id"] in counted:
            raise CellError("match_id is also in matches.csv")
        if not is_match(row["chain_id"]):
            raise CellError("chain_id must be a match code")
        if starts is not None and row["chain_id"] not in starts:
            raise CellError(
                "chain_id must be the match_id of the first match of a chain in this file"
            )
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

    return parse_rows(data, WITHHELD_FILE, COLUMNS, parse_row)


def chains_between(rows: Iterable[WithheldMatch], first: date, last: date) -> Counter[ChainState]:
    """The withheld chains with a match on one of these days, each once, by their state."""
    states = {row.chain_id: row.status_at_export for row in rows if first <= row.played_on <= last}
    return Counter(states.values())


def _chain_starts(data: bytes) -> set[str] | None:
    """The match_ids that start a chain, so that each row can be checked in file order.

    None when the file cannot be read to its end: the start of a chain may come
    after the fault, and parse_rows reports the fault. A row with the wrong
    number of cells may be a start, so that it is named and not the rows of its
    chain.
    """
    try:
        rows = list(csv.reader(io.StringIO(data.decode(), newline=""), strict=True))
    except (UnicodeDecodeError, csv.Error):
        return None
    return {
        cells[0] for cells in rows if cells and (len(cells) != len(COLUMNS) or cells[0] == cells[2])
    }
