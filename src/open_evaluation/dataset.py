# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read and write matches.csv, as METHOD.md section 2 defines it.

Reasons name the column and what it allows. They never repeat the cell.
"""

import csv
import hashlib
import io
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Literal

from open_engine import (
    GameFormat,
    InvalidMatchError,
    Match,
    MatchType,
    RatingFormat,
    ScoringType,
    ledger_order,
)

from . import OpenEvalError
from .codes import is_club, is_event, is_match, is_player, is_submitter

MATCHES_FILE = "matches.csv"
COLUMNS = (
    "match_id",
    "played_on",
    "played_at",
    "sequence",
    "rating_format",
    "match_type",
    "event",
    "club",
    "scoring",
    "points_to",
    "win_by",
    "cap",
    "best_of",
    "team_a",
    "team_b",
    "games",
    "confirmed_teams",
    "submitted_via",
    "submitter",
    "submitter_team",
)

# At most 18 digits, far above any real value and below the length int() refuses.
_NUMBER = "(?:0|[1-9][0-9]{0,17})"
_SEQUENCE = re.compile(_NUMBER)
_GAMES = re.compile(f"{_NUMBER}-{_NUMBER}(?:;{_NUMBER}-{_NUMBER})*")
_DATE = re.compile("[0-9]{4}-[0-9]{2}-[0-9]{2}")
# The backend's field holds no larger one.
_CAP = re.compile("[1-9][0-9]{0,4}")
# The export gives no doubles category, because one would show gender divisions.
_FORMATS = {kind.value: kind for kind in (RatingFormat.SINGLES, RatingFormat.DOUBLES)}
_CONFIRMED_TEAMS = ("", "A", "B", "A;B")


class SubmittedVia(StrEnum):
    """What kind of account submitted a match."""

    USER = "user"
    APP = "app"


@dataclass(frozen=True)
class MatchRecord:
    """One row of matches.csv: the engine's match and the columns it does not use.

    The file says which teams confirmed, and the engine asks for players. So confirmed_by of
    the match has one player of each such team, the first by code.
    """

    match: Match
    event: str | None
    club: str | None
    submitted_via: SubmittedVia
    submitter: str
    submitter_team: Literal["A", "B"] | None


class InputError(OpenEvalError):
    """The first bad row of an input file, or a fault of the whole file.

    match_id is None when the row has no valid one, and the line names it then.
    """

    exit_code = 1

    def __init__(
        self, match_id: str | None, reason: str, line: int | None = None, file: str = MATCHES_FILE
    ) -> None:
        self.match_id = match_id
        self.reason = reason
        self.line = line
        place = f"line {line}" if match_id is None else f"match {match_id}"
        super().__init__(f"{file}: {place}: {reason}")


class CellError(Exception):
    """A cell holds something its column does not allow."""


def data_version(data: bytes) -> str:
    """The data version of a file with these bytes."""
    return hashlib.sha256(data).hexdigest()[:12]


def parse_rows[Row](
    data: bytes,
    file: str,
    columns: Sequence[str],
    parse_row: Callable[[Mapping[str, str]], Row],
) -> list[Row]:
    """The rows of a CSV file in file order. The first column must be a unique match_id."""
    try:
        text = data.decode()
    except UnicodeDecodeError as error:
        line = data.count(b"\n", 0, error.start) + 1
        raise InputError(None, "the file must be UTF-8", line, file) from None
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows: list[Row] = []
    seen: set[str] = set()
    line = 1
    try:
        if next(reader, None) != list(columns):
            header = f"the header must be the {len(columns)} columns of METHOD.md section 2"
            raise InputError(None, f"{header}, in order", line, file)
        line = reader.line_num + 1
        for cells in reader:
            match_id = cells[0] if cells and is_match(cells[0]) else None
            try:
                if len(cells) != len(columns):
                    raise CellError(f"the row must have {len(columns)} cells")
                if match_id is None:
                    raise CellError("match_id must be a match code")
                if match_id in seen:
                    raise CellError("match_id appears more than once")
                rows.append(parse_row(dict(zip(columns, cells, strict=True))))
            except (CellError, InvalidMatchError) as error:
                raise InputError(match_id, str(error), line, file) from None
            seen.add(match_id)
            line = reader.line_num + 1
    except csv.Error:
        raise InputError(None, "the file is not valid CSV", line, file) from None
    return rows


def choose[Value](column: str, cell: str, allowed: Mapping[str, Value]) -> Value:
    """The value a cell stands for, from the ones its column allows."""
    if cell not in allowed:
        values = ", ".join(allowed)
        raise CellError(f"{column} must be {'one of ' if len(allowed) > 1 else ''}{values}")
    return allowed[cell]


def members[Kind: StrEnum](kind: type[Kind]) -> dict[str, Kind]:
    """The members of an enum by their values, for choose."""
    return {member.value: member for member in kind}


def parse_date(column: str, cell: str) -> date:
    try:
        if _DATE.fullmatch(cell):
            return date.fromisoformat(cell)
    except ValueError:
        pass
    raise CellError(f"{column} must be a date written YYYY-MM-DD")


def _parse_sequence(cell: str) -> int:
    if not _SEQUENCE.fullmatch(cell):
        raise CellError("sequence must be a whole number, 0 or more")
    return int(cell)


def _parse_cap(cell: str, points_to: int) -> int | None:
    if not cell:
        return None
    if _CAP.fullmatch(cell) and int(cell) > points_to:
        return int(cell)
    raise CellError("cap must be empty or a whole number above points_to, with at most 5 digits")


def _parse_optional_code(column: str, cell: str, is_code: Callable[[str], bool]) -> str | None:
    if cell and not is_code(cell):
        raise CellError(f"{column} must be empty or one code")
    return cell or None


def _parse_team(column: str, cell: str) -> tuple[str, ...]:
    players = tuple(cell.split(";"))
    if not all(is_player(player) for player in players):
        raise CellError(f"{column} must be player codes separated by ;")
    return players


def _parse_games(cell: str) -> tuple[tuple[int, int], ...]:
    if not _GAMES.fullmatch(cell):
        raise CellError("games must be scores written a-b and separated by ;")
    pairs = (game.split("-") for game in cell.split(";"))
    return tuple((int(score_a), int(score_b)) for score_a, score_b in pairs)


def _parse_confirmed_teams(cell: str, match: Match) -> frozenset[str]:
    """One player of each team that confirmed. Which one changes nothing for the engine."""
    if cell not in _CONFIRMED_TEAMS:
        raise CellError("confirmed_teams must be A, B, A;B or empty")
    teams = {"A": match.team_a, "B": match.team_b}
    return frozenset(min(teams[name]) for name in cell.split(";") if name)


def _check_submitter(record: MatchRecord) -> None:
    if not is_player(record.submitter) and not is_submitter(record.submitter):
        raise CellError("submitter must be a player code or an S- code")
    if record.submitted_via is SubmittedVia.APP and not is_submitter(record.submitter):
        raise CellError("submitter must be an S- code when submitted_via is app")
    if record.submitter in record.match.team_a:
        played_on_team = "A"
    elif record.submitter in record.match.team_b:
        played_on_team = "B"
    else:
        played_on_team = None
    if record.submitter_team != played_on_team:
        raise CellError(
            "submitter_team must be the team the submitter played on, "
            "or empty when they did not play"
        )


def parse_schedule_cells(row: Mapping[str, str]) -> Match:
    """The match that the twelve schedule columns describe, without its scores.

    The other fields keep the engine's defaults.
    """
    if row["played_at"]:
        raise CellError("played_at must be empty")
    points_to = choose("points_to", row["points_to"], {"11": 11, "15": 15, "21": 21})
    return Match(
        match_id=row["match_id"],
        played_on=parse_date("played_on", row["played_on"]),
        sequence=_parse_sequence(row["sequence"]),
        rating_format=choose("rating_format", row["rating_format"], _FORMATS),
        game_format=GameFormat(
            scoring=choose("scoring", row["scoring"], members(ScoringType)),
            points_to=points_to,
            win_by=choose("win_by", row["win_by"], {"1": 1, "2": 2}),
            cap=_parse_cap(row["cap"], points_to),
        ),
        best_of=choose("best_of", row["best_of"], {"1": 1, "3": 3, "5": 5}),
        team_a=_parse_team("team_a", row["team_a"]),
        team_b=_parse_team("team_b", row["team_b"]),
        games=(),
    )


def _parse_match(row: Mapping[str, str]) -> MatchRecord:
    if row["submitter_team"] not in ("", "A", "B"):
        raise CellError("submitter_team must be A, B or empty")
    match = parse_schedule_cells(row)
    match = replace(
        match,
        match_type=choose("match_type", row["match_type"], members(MatchType)),
        games=_parse_games(row["games"]),
        confirmed_by=_parse_confirmed_teams(row["confirmed_teams"], match),
    )
    record = MatchRecord(
        match=match,
        event=_parse_optional_code("event", row["event"], is_event),
        club=_parse_optional_code("club", row["club"], is_club),
        submitted_via=choose("submitted_via", row["submitted_via"], members(SubmittedVia)),
        submitter=row["submitter"],
        submitter_team=row["submitter_team"] or None,
    )
    match.validate()
    _check_submitter(record)
    return record


def parse_matches(data: bytes) -> list[MatchRecord]:
    """The matches of a matches.csv with these bytes, in the engine's order of play."""
    records = parse_rows(data, MATCHES_FILE, COLUMNS, _parse_match)
    return sorted(records, key=lambda record: ledger_order(record.match))


def read_matches(path: Path) -> list[MatchRecord]:
    return parse_matches(path.read_bytes())


def write_matches(path: Path, records: Iterable[MatchRecord]) -> None:
    """Write the records in the order of play. Raises InputError if they could not be read back."""
    path.write_bytes(matches_csv(records))


def matches_csv(records: Iterable[MatchRecord]) -> bytes:
    """The matches.csv with these records, as write_matches writes it."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for record in sorted(records, key=lambda record: ledger_order(record.match)):
        writer.writerow(_cells(record))
    data = out.getvalue().encode()
    parse_matches(data)
    return data


def _confirmed_teams(match: Match) -> str:
    """The teams with a player who confirmed, as the file names them."""
    if not match.confirmed_by <= {*match.team_a, *match.team_b}:
        raise InputError(match.match_id, "confirmed_by must hold players of the match only")
    teams = {"A": match.team_a, "B": match.team_b}
    return ";".join(name for name, team in teams.items() if match.confirmed_by & set(team))


def _cells(record: MatchRecord) -> tuple[str | int, ...]:
    """The cells of a record, in the order of COLUMNS."""
    match = record.match
    return (
        match.match_id,
        match.played_on.isoformat(),
        match.played_at.isoformat() if match.played_at else "",
        match.sequence,
        match.rating_format.value,
        match.match_type.value,
        record.event or "",
        record.club or "",
        match.game_format.scoring.value,
        match.game_format.points_to,
        match.game_format.win_by,
        "" if match.game_format.cap is None else match.game_format.cap,
        match.best_of,
        ";".join(match.team_a),
        ";".join(match.team_b),
        ";".join(f"{score_a}-{score_b}" for score_a, score_b in match.games),
        _confirmed_teams(match),
        record.submitted_via.value,
        record.submitter,
        record.submitter_team or "",
    )
