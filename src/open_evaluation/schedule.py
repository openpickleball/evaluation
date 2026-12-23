# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read who played, when and in which format from a matches.csv, and never a score.

METHOD.md section 8 lets the weekly count read these ten columns only. The lock
uses the same reader, because it reads no outcome either.
"""

import csv
import io
from collections.abc import Callable, Iterable, Mapping

from open_engine import Match, ledger_order

from .codes import is_club, is_event, is_match, is_player, is_submitter
from .dataset import COLUMNS, MATCHES_FILE, CellError, parse_rows, parse_schedule_cells

SCHEDULE_COLUMNS = (
    "match_id",
    "played_on",
    "played_at",
    "sequence",
    "rating_format",
    "scoring",
    "points_to",
    "best_of",
    "team_a",
    "team_b",
)


def _is_account(text: str) -> bool:
    return is_player(text) or is_submitter(text)


_CODE_COLUMNS: dict[str, Callable[[str], bool]] = {
    "match_id": is_match,
    "event": is_event,
    "club": is_club,
    "team_a": is_player,
    "team_b": is_player,
    "confirmed_by": is_player,
    "submitter": _is_account,
}


def parse_schedule(data: bytes) -> list[Match]:
    """The matches of a matches.csv with these bytes, in order of play and without scores."""
    matches = parse_rows(data, MATCHES_FILE, COLUMNS, _parse_match)
    return sorted(matches, key=ledger_order)


def _parse_match(row: Mapping[str, str]) -> Match:
    match = parse_schedule_cells({column: row[column] for column in SCHEDULE_COLUMNS})
    # The engine's own check of a match also needs its scores, so it cannot run here.
    size = match.rating_format.team_size
    for column, team in (("team_a", match.team_a), ("team_b", match.team_b)):
        if len(team) != size:
            raise CellError(f"{column} must have {size} player{'s' if size > 1 else ''}")
    players = match.team_a + match.team_b
    if len(set(players)) != len(players):
        raise CellError("a player appears more than once")
    return match


def codes_in(data: bytes) -> frozenset[str]:
    """Every player, match, event, club and submitter code of a matches.csv.

    This is for the identifier check of a public text, which needs the columns
    that parse_schedule leaves out.
    """
    return frozenset().union(*parse_rows(data, MATCHES_FILE, COLUMNS, _row_codes))


def _row_codes(row: Mapping[str, str]) -> set[str]:
    codes: set[str] = set()
    for column, is_code in _CODE_COLUMNS.items():
        found = row[column].split(";") if row[column] else []
        if not all(is_code(code) for code in found):
            raise CellError(f"{column} must hold codes of its kind only")
        codes.update(found)
    return codes


def schedule_csv(matches: Iterable[Match]) -> bytes:
    """The ten columns of these matches as a CSV file, in order of play."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(SCHEDULE_COLUMNS)
    for match in sorted(matches, key=ledger_order):
        writer.writerow(
            (
                match.match_id,
                match.played_on.isoformat(),
                match.played_at.isoformat() if match.played_at else "",
                match.sequence,
                match.rating_format.value,
                match.game_format.scoring.value,
                match.game_format.points_to,
                match.best_of,
                ";".join(match.team_a),
                ";".join(match.team_b),
            )
        )
    return out.getvalue().encode()
