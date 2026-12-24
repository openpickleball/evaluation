# SPDX-License-Identifier: AGPL-3.0-or-later
"""The matches.csv that the backend writes, as every reader of it takes it."""

from pathlib import Path

import pytest
from open_engine import Config, GameFormat, Match, RatingFormat

from conftest import engine_match, match_id, player
from export_rows import APP, BACKEND_COLUMNS, USER, export_csv, export_row, in_day_order
from open_evaluation.dataset import (
    COLUMNS,
    InputError,
    parse_matches,
    read_matches,
    write_matches,
)
from open_evaluation.eligibility import eligible
from open_evaluation.game_share import expected_match_share
from open_evaluation.predict import predict
from open_evaluation.schedule import (
    SCHEDULE_COLUMNS,
    codes_in,
    parse_schedule,
    schedule_csv,
)
from score_data import records_of

SINGLES = {"rating_format": "singles", "team_a": player(1), "team_b": player(3)}
BAD_RULES = [
    {"win_by": "0"},
    {"win_by": "3"},
    {"win_by": ""},
    {"win_by": "02"},
    {"cap": "11"},
    {"cap": "5"},
    {"cap": "0"},
    {"cap": "-15"},
    {"cap": "015"},
    {"cap": "15.0"},
    {"cap": "none"},
    {"cap": "100000"},
    {"points_to": "21", "cap": "15", "games": "21-5"},
]


def message(read: object, row: dict[str, str]) -> str:
    with pytest.raises(InputError) as error:
        read(export_csv(row))
    return str(error.value)


def test_the_columns_are_those_of_the_backend() -> None:
    assert COLUMNS == BACKEND_COLUMNS
    assert SCHEDULE_COLUMNS == (
        "match_id",
        "played_on",
        "played_at",
        "sequence",
        "rating_format",
        "scoring",
        "points_to",
        "win_by",
        "cap",
        "best_of",
        "team_a",
        "team_b",
    )


@pytest.mark.parametrize("read", [parse_matches, parse_schedule, codes_in])
def test_the_header_with_the_confirming_players_is_refused(read: object) -> None:
    data = export_csv(export_row()).replace(b"confirmed_teams", b"confirmed_by")
    with pytest.raises(InputError, match="line 1: the header must be the 20 columns"):
        read(data)


@pytest.mark.parametrize("read", [parse_matches, parse_schedule])
def test_a_time_of_play_is_refused(read: object) -> None:
    found = message(read, export_row(played_at="2027-03-14T18:30:00-05:00"))
    assert found == f"matches.csv: match {match_id(1)}: played_at must be empty"


@pytest.mark.parametrize("read", [parse_matches, parse_schedule])
@pytest.mark.parametrize("kind", ["mixed_doubles", "doubles_men", "doubles_women"])
def test_a_doubles_category_is_refused(kind: str, read: object) -> None:
    found = message(read, export_row(rating_format=kind))
    assert found.endswith("rating_format must be one of singles, doubles")


@pytest.mark.parametrize("change", BAD_RULES)
def test_every_reader_refuses_the_same_game_rules_in_the_same_words(change: dict[str, str]) -> None:
    row = export_row(**change)
    assert message(parse_schedule, row) == message(parse_matches, row)
    assert ("win_by must be" if "win_by" in change else "cap must be") in message(
        parse_schedule, row
    )


@pytest.mark.parametrize(
    ("change", "rules"),
    [
        ({"win_by": "1", "games": "11-10"}, GameFormat(win_by=1)),
        ({"cap": "12", "games": "12-11"}, GameFormat(cap=12)),
        ({"win_by": "1", "cap": "15"}, GameFormat(win_by=1, cap=15)),
        ({"cap": "32767"}, GameFormat(cap=32767)),
        ({"cap": "99999"}, GameFormat(cap=99999)),
    ],
)
def test_the_real_game_rules_are_read_by_every_reader(
    change: dict[str, str], rules: GameFormat
) -> None:
    data = export_csv(export_row(**change))
    [record], [match] = parse_matches(data), parse_schedule(data)
    assert record.match.game_format == match.game_format == rules


def test_the_history_of_a_lock_holds_both_rules() -> None:
    row = export_row(win_by="1", cap="15", best_of="3")
    lines = schedule_csv(parse_schedule(export_csv(row))).decode().splitlines()
    assert lines[0].split(",") == list(SCHEDULE_COLUMNS)
    assert lines[1].split(",")[5:10] == ["side_out", "11", "1", "15", "3"]


def test_a_team_that_confirmed_gives_its_first_player_by_code() -> None:
    swapped = {"team_a": f"{player(9)};{player(2)}", "submitter": player(9)}
    confirmed = {
        teams: parse_matches(export_csv(export_row(confirmed_teams=teams, **swapped)))[
            0
        ].match.confirmed_by
        for teams in ("A;B", "A", "B", "")
    }
    assert confirmed == {
        "A;B": {player(2), player(3)},
        "A": {player(2)},
        "B": {player(3)},
        "": frozenset(),
    }


@pytest.mark.parametrize("cell", ["B;A", "A;A", "C", "a", "A;", ";", "A,B", player(1)])
def test_any_other_confirming_team_is_refused_without_its_text(cell: str) -> None:
    found = message(parse_matches, export_row(confirmed_teams=cell))
    assert found.endswith("confirmed_teams must be A, B, A;B or empty")


def test_what_is_written_is_what_the_backend_wrote(tmp_path: Path) -> None:
    rows = in_day_order(
        [
            export_row(1, confirmed_teams="A"),
            export_row(2, confirmed_teams="B", win_by="1", games="11-10"),
            export_row(3, confirmed_teams="", cap="15", match_type="league"),
            export_row(4, played_on="2027-03-15", submitter=USER, submitter_team=""),
            export_row(5, submitted_via="app", submitter=APP, submitter_team="", scoring="rally"),
            export_row(6, played_on="2027-03-13", **SINGLES),
        ]
    )
    data = export_csv(*rows)
    records = parse_matches(data)
    write_matches(tmp_path / "matches.csv", records)
    assert (tmp_path / "matches.csv").read_bytes() == data
    assert read_matches(tmp_path / "matches.csv") == records


@pytest.mark.parametrize(
    "match",
    [
        engine_match(1, rating_format=RatingFormat.MIXED_DOUBLES),
        engine_match(1, game_format=GameFormat(win_by=3), games=((11, 5),)),
        engine_match(1, confirmed_by=frozenset({player(9)})),
    ],
)
def test_nothing_is_written_that_could_not_be_read_back(match: Match, tmp_path: Path) -> None:
    with pytest.raises(InputError):
        write_matches(tmp_path / "matches.csv", records_of([match]))
    assert list(tmp_path.iterdir()) == []


def test_the_codes_of_a_file_need_no_confirming_team() -> None:
    found = codes_in(export_csv(export_row(submitter=USER, submitter_team="")))
    assert found == {match_id(1), USER, *(player(one) for one in (1, 2, 3, 4))}


def season() -> list[dict[str, str]]:
    """Six league matches, and then one self-reported match for each confirmed_teams."""
    days = [export_row(n, played_on=f"2027-03-{n:02d}", match_type="league") for n in range(1, 7)]
    teams = ("A;B", "A", "B", "")
    last = [
        export_row(7 + n, played_on=f"2027-03-{20 + n}", confirmed_teams=one)
        for n, one in enumerate(teams)
    ]
    return [*days, *last]


def test_only_a_self_reported_match_that_both_teams_confirmed_is_rated() -> None:
    ledger = [record.match for record in parse_matches(export_csv(*season()))]
    predicted = {one.match_id for one in predict(ledger, Config.published("v1"))}
    assert match_id(7) in predicted
    assert predicted.isdisjoint(match_id(number) for number in (8, 9, 10))


def test_matches_with_other_rules_count_and_are_predicted() -> None:
    rules = ({"win_by": "1"}, {"cap": "15"}, {"win_by": "1", "cap": "13"}, {"cap": "12"})
    rows = [
        export_row(number, played_on=f"2027-03-{number:02d}", match_type="league")
        | rules[number % 4]
        for number in range(1, 9)
    ]
    cfg = Config.published("v1")
    ledger = [record.match for record in parse_matches(export_csv(*rows))]
    # The first five are the earlier matches of the others.
    assert [match.match_id for match in eligible(ledger, cfg)] == [match_id(n) for n in (6, 7, 8)]
    assert {one.match_id for one in predict(ledger, cfg)} >= {match_id(n) for n in (6, 7, 8)}
    assert [match.match_id for match in eligible(parse_schedule(export_csv(*rows)), cfg)] == [
        match_id(n) for n in (6, 7, 8)
    ]
    for match in ledger:
        assert 0 < expected_match_share(0.5, match) < 1
