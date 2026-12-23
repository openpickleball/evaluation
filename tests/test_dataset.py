# SPDX-License-Identifier: AGPL-3.0-or-later
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from open_engine import GameFormat, Match, MatchType, RatingFormat

from conftest import csv_bytes, match_id, match_row, player
from open_evaluation.dataset import (
    COLUMNS,
    InputError,
    MatchRecord,
    SubmittedVia,
    data_version,
    parse_matches,
    read_matches,
    write_matches,
)

CLUB = "C-TEST-0001"
EVENT = "E-TEST-0001"
SUBMITTER = "S-test0001"


def error_for(data: bytes) -> InputError:
    with pytest.raises(InputError) as error:
        parse_matches(data)
    return error.value


def test_a_row_becomes_an_engine_match_and_the_other_columns() -> None:
    row = match_row(
        played_at="2027-03-14T18:30:00-05:00",
        sequence="4",
        event=EVENT,
        club=CLUB,
    )
    assert parse_matches(csv_bytes(row)) == [
        MatchRecord(
            match=Match(
                match_id=match_id(1),
                team_a=(player(1), player(2)),
                team_b=(player(3), player(4)),
                games=((11, 5), (9, 11), (12, 10)),
                played_on=date(2027, 3, 14),
                rating_format=RatingFormat.DOUBLES,
                match_type=MatchType.SELF_REPORTED,
                best_of=3,
                game_format=GameFormat(),
                played_at=datetime(2027, 3, 14, 18, 30, tzinfo=timezone(timedelta(hours=-5))),
                sequence=4,
                confirmed_by=frozenset({player(1), player(3)}),
            ),
            event=EVENT,
            club=CLUB,
            submitted_via=SubmittedVia.USER,
            submitter=player(1),
            submitter_team="A",
        )
    ]


def test_empty_cells_become_none() -> None:
    row = match_row(submitted_via="app", submitter=SUBMITTER, submitter_team="", confirmed_by="")
    (record,) = parse_matches(csv_bytes(row))
    assert (record.match.played_at, record.event, record.club) == (None, None, None)
    assert record.submitter_team is None
    assert record.match.confirmed_by == frozenset()


@pytest.mark.parametrize(
    "changes",
    [
        {"rating_format": "singles", "team_a": player(1), "team_b": player(3)},
        {"rating_format": "mixed_doubles", "match_type": "tournament"},
        {"rating_format": "doubles_men", "match_type": "league"},
        {"rating_format": "doubles_women", "match_type": "rec_verified"},
        {"scoring": "rally", "points_to": "21", "best_of": "1", "games": "21-19"},
        {"points_to": "15", "best_of": "5", "games": "15-0;15-0;17-15"},
        {"played_at": "2027-03-14T18:30:00Z"},
        {"submitter": player(4), "submitter_team": "B"},
        {"submitter": player(9), "submitter_team": ""},
        {"submitter": SUBMITTER, "submitter_team": ""},
    ],
)
def test_every_allowed_value_is_accepted(changes: dict[str, str]) -> None:
    assert len(parse_matches(csv_bytes(match_row(**changes)))) == 1


ONE_CODE = "must be empty or one code"
TEAM_RULE = "must be the team the submitter played on, or empty when they did not play"


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"played_on": ""}, "played_on must be a date written YYYY-MM-DD"),
        ({"played_on": "2027-02-30"}, "played_on must be a date written YYYY-MM-DD"),
        ({"played_on": "20270314"}, "played_on must be a date written YYYY-MM-DD"),
        (
            {"played_at": "2027-03-14T18:30:00"},
            "played_at must be empty or a date and time with a UTC offset",
        ),
        (
            {"played_at": "2027-03-14"},
            "played_at must be empty or a date and time with a UTC offset",
        ),
        (
            {"played_at": "2027-03-14T25:30:00Z"},
            "played_at must be empty or a date and time with a UTC offset",
        ),
        ({"played_at": "2027-03-15T18:30:00Z"}, "played_at must fall on played_on"),
        *(
            (
                {"played_on": day, "played_at": time},
                "played_at must be empty or a date and time with a UTC offset",
            )
            for day, time in (
                ("2027-03-15", "2027-03-14T24:00:00Z"),
                ("2027-03-15", "2027-03-14T24:00Z"),
                ("2027-03-14", "2027-03-14T18:60:00Z"),
                ("2027-03-14", "2027-03-14T18:30:60Z"),
                ("2027-03-14", "2027-03-14T18:30:00+24:00"),
                ("2027-03-14", "2027-03-14T18:30:00+05:60"),
            )
        ),
        ({"sequence": ""}, "sequence must be a whole number, 0 or more"),
        ({"sequence": "-1"}, "sequence must be a whole number, 0 or more"),
        ({"sequence": "01"}, "sequence must be a whole number, 0 or more"),
        ({"sequence": "\u0661"}, "sequence must be a whole number, 0 or more"),
        ({"sequence": "9" * 5000}, "sequence must be a whole number, 0 or more"),
        (
            {"rating_format": "Doubles"},
            "rating_format must be one of singles, doubles, mixed_doubles, "
            "doubles_men, doubles_women",
        ),
        (
            {"match_type": "friendly"},
            "match_type must be one of tournament, league, rec_verified, self_reported",
        ),
        ({"event": CLUB}, f"event {ONE_CODE}"),
        ({"club": EVENT}, f"club {ONE_CODE}"),
        ({"scoring": ""}, "scoring must be one of side_out, rally"),
        ({"points_to": "12"}, "points_to must be one of 11, 15, 21"),
        ({"win_by": "1"}, "win_by must be 2"),
        ({"cap": "15"}, "cap must be empty"),
        ({"best_of": "2"}, "best_of must be one of 1, 3, 5"),
        ({"team_a": ""}, "team_a must be player codes separated by ;"),
        ({"team_b": f"{player(3)}; {player(4)}"}, "team_b must be player codes separated by ;"),
        ({"team_b": player(3)}, "doubles requires 2 player(s) per team"),
        (
            {"team_b": f"{player(3)};{player(1)}"},
            "A player cannot appear more than once in a match",
        ),
        ({"games": ""}, "games must be scores written a-b and separated by ;"),
        ({"games": "11-05;11-5"}, "games must be scores written a-b and separated by ;"),
        ({"games": "11-10;11-5"}, "Game was not won by the required margin"),
        ({"games": "11-5"}, "Match score does not contain a completed winner"),
        ({"confirmed_by": "me"}, "confirmed_by must be empty or player codes separated by ;"),
        ({"confirmed_by": player(9)}, "confirmed_by may only contain match participants"),
        (
            {"confirmed_by": f"{player(1)};{player(1)}"},
            "confirmed_by must name each player once",
        ),
        ({"submitted_via": "organizer"}, "submitted_via must be one of user, app"),
        ({"submitter": ""}, "submitter must be a player code or an S- code"),
        ({"submitter": "12345678"}, "submitter must be a player code or an S- code"),
        ({"submitted_via": "app"}, "submitter must be an S- code when submitted_via is app"),
        ({"submitter_team": "a"}, "submitter_team must be A, B or empty"),
        ({"submitter_team": "B"}, f"submitter_team {TEAM_RULE}"),
        ({"submitter_team": ""}, f"submitter_team {TEAM_RULE}"),
        ({"submitter": player(9)}, f"submitter_team {TEAM_RULE}"),
        ({"submitter": SUBMITTER}, f"submitter_team {TEAM_RULE}"),
        ({"submitted_via": "app", "submitter": SUBMITTER}, f"submitter_team {TEAM_RULE}"),
    ],
)
def test_a_bad_value_stops_the_file(changes: dict[str, str], reason: str) -> None:
    error = error_for(csv_bytes(match_row(1), match_row(2, **changes)))
    assert (error.match_id, error.reason, error.line) == (match_id(2), reason, 3)
    assert str(error) == f"matches.csv: match {match_id(2)}: {reason}"


@pytest.mark.parametrize("value", ["", "7", "m-test-0000-0002", " " + match_id(2)])
def test_a_row_without_a_match_code_is_named_by_line(value: str) -> None:
    error = error_for(csv_bytes(match_row(1), match_row(2, match_id=value)))
    assert str(error) == "matches.csv: line 3: match_id must be a match code"
    assert error.match_id is None


def test_the_first_bad_row_in_the_file_is_the_one_named() -> None:
    data = csv_bytes(
        match_row(1),
        match_row(2, played_on="2027-03-20", cap="1"),
        match_row(3, played_on="2027-03-01", cap="1"),
    )
    assert error_for(data).match_id == match_id(2)


def test_a_repeated_match_id_is_a_bad_row() -> None:
    error = error_for(csv_bytes(match_row(1), match_row(1)))
    assert str(error) == f"matches.csv: match {match_id(1)}: match_id appears more than once"
    assert error.line == 3


def test_a_row_with_a_missing_cell_is_named() -> None:
    data = csv_bytes(match_row(1)).removesuffix(b",A\n") + b"\n"
    assert error_for(data).reason == "the row must have 20 cells"


HEADER = ",".join(COLUMNS)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "line 1: the header must be the 20 columns of METHOD.md section 2, in order"),
        (
            HEADER.replace("event,club", "club,event").encode(),
            "line 1: the header must be the 20 columns of METHOD.md section 2, in order",
        ),
        (
            f"\ufeff{HEADER}\n".encode(),
            "line 1: the header must be the 20 columns of METHOD.md section 2, in order",
        ),
        (f"{HEADER}\n\xe9".encode("latin-1"), "line 2: the file must be UTF-8"),
        (f'{HEADER}\n"M-'.encode(), "line 2: the file is not valid CSV"),
        (f'{HEADER}\n"M"x,'.encode(), "line 2: the file is not valid CSV"),
        (f"{HEADER}\n\n".encode(), "line 2: the row must have 20 cells"),
    ],
)
def test_a_broken_file_is_an_error(data: bytes, message: str) -> None:
    error = error_for(data)
    assert error.match_id is None
    assert str(error) == f"matches.csv: {message}"


def test_a_file_with_no_rows_has_no_matches() -> None:
    assert parse_matches(f"{HEADER}\n".encode()) == []


def ordered_rows() -> list[dict[str, str]]:
    """Rows in the order of play, each decided by a different part of the rule."""
    return [
        match_row(9, played_on="2027-03-13", played_at="2027-03-13T23:00:00-05:00"),
        match_row(3, sequence="1"),
        match_row(4, sequence="1"),
        match_row(1, sequence="2"),
        match_row(8, played_at="2027-03-14T10:00:00+02:00", sequence="9"),
        match_row(7, played_at="2027-03-14T09:00:00+00:00", sequence="1"),
        match_row(2, played_at="2027-03-14T09:00:00+00:00", sequence="2"),
    ]


def test_rows_come_back_in_the_order_of_play() -> None:
    rows = ordered_rows()
    records = parse_matches(csv_bytes(*reversed(rows)))
    assert [record.match.match_id for record in records] == [row["match_id"] for row in rows]


def test_a_canonical_file_is_written_back_byte_for_byte(tmp_path: Path) -> None:
    source, copy = tmp_path / "source.csv", tmp_path / "copy.csv"
    source.write_bytes(csv_bytes(*ordered_rows(), match_row(10, played_on="2027-04-01")))
    write_matches(copy, read_matches(source))
    assert copy.read_bytes() == source.read_bytes()


def test_writing_puts_a_file_in_its_canonical_form(tmp_path: Path) -> None:
    messy = csv_bytes(
        match_row(2, played_at="2027-03-14T18:30Z", confirmed_by=f"{player(3)};{player(1)}"),
        match_row(1),
    ).replace(b"\n", b"\r\n")
    path = tmp_path / "out.csv"
    write_matches(path, parse_matches(messy))
    assert path.read_bytes() == csv_bytes(
        match_row(1), match_row(2, played_at="2027-03-14T18:30:00+00:00")
    )


def test_a_record_that_could_not_be_read_back_is_not_written(tmp_path: Path) -> None:
    (record,) = parse_matches(csv_bytes(match_row()))
    path = tmp_path / "out.csv"
    with pytest.raises(InputError, match="match_id appears more than once"):
        write_matches(path, [record, record])
    assert not path.exists()


def test_data_version_is_the_start_of_the_sha256() -> None:
    assert data_version(b"abc") == "ba7816bf8f01"
