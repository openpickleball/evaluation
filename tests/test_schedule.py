# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import replace
from itertools import product

import pytest

from conftest import csv_bytes, match_id, match_row, player
from open_evaluation import dataset
from open_evaluation.dataset import InputError, parse_matches
from open_evaluation.schedule import SCHEDULE_COLUMNS, codes_in, parse_schedule, schedule_csv

MIXED_ROWS = [
    match_row(2, sequence="1", played_at="2027-03-14T18:30:00-05:00"),
    match_row(1, points_to="15", best_of="1", games="15-3"),
    match_row(
        3,
        played_on="2027-03-10",
        rating_format="singles",
        scoring="rally",
        team_a=player(1),
        team_b=player(9),
        confirmed_by="",
        games="11-5;11-5",
    ),
]


def test_the_columns_are_the_ten_that_the_count_may_read() -> None:
    assert SCHEDULE_COLUMNS == (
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


def test_the_matches_are_the_same_ones_without_the_other_columns() -> None:
    data = csv_bytes(*MIXED_ROWS)
    blank = {"games": (), "confirmed_by": frozenset()}
    full = [replace(record.match, **blank) for record in parse_matches(data)]
    schedule = parse_schedule(data)
    assert [match.match_id for match in schedule] == [match_id(3), match_id(1), match_id(2)]
    assert [replace(match, match_type=other.match_type) for match, other in
            zip(schedule, full, strict=True)] == full  # fmt: skip


@pytest.mark.parametrize("games", ["", "unreadable", "11-5"])
def test_the_scores_are_never_read(games: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(cell: str) -> None:
        raise AssertionError("the scores were parsed")

    monkeypatch.setattr(dataset, "_parse_games", refuse)
    changed = [row | {"games": games} for row in MIXED_ROWS]
    assert parse_schedule(csv_bytes(*changed)) == parse_schedule(csv_bytes(*MIXED_ROWS))


def test_only_the_ten_columns_reach_the_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = set()
    real = dataset.parse_schedule_cells

    def watch(row: dict[str, str]) -> object:
        seen.update(row)
        return real(row)

    monkeypatch.setattr("open_evaluation.schedule.parse_schedule_cells", watch)
    parse_schedule(csv_bytes(*MIXED_ROWS))
    assert seen == set(SCHEDULE_COLUMNS)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"team_a": player(1)}, "requires 2 player"),
        ({"team_b": f"{player(3)};{player(1)}"}, "more than once"),
        ({"rating_format": "singles"}, "requires 1 player"),
        ({"played_on": "14/03/2027"}, "played_on"),
        ({"points_to": "12"}, "points_to"),
    ],
)
def test_a_row_that_cannot_be_counted_is_refused(change: dict[str, str], reason: str) -> None:
    with pytest.raises(InputError, match=reason) as error:
        parse_schedule(csv_bytes(match_row(1), match_row(2, **change)))
    assert error.value.match_id == match_id(2)


def test_every_format_of_the_file_can_be_counted() -> None:
    sides = {"singles": (player(1), player(3))}
    formats = ("singles", "doubles", "mixed_doubles", "doubles_men", "doubles_women")
    pair = (f"{player(1)};{player(2)}", f"{player(3)};{player(4)}")
    rows = [
        {"rating_format": kind, "scoring": scoring, "points_to": points, "best_of": games}
        | dict(zip(("team_a", "team_b"), sides.get(kind, pair), strict=True))
        for kind, scoring, points, games in product(
            formats, ("side_out", "rally"), ("11", "15", "21"), ("1", "3", "5")
        )
    ]
    data = csv_bytes(*(match_row(number, **row) for number, row in enumerate(rows, start=1)))
    matches = parse_schedule(data)
    assert len(matches) == 90
    assert all(match.games == () for match in matches)


def test_every_code_is_found_without_reading_a_score() -> None:
    rows = [
        match_row(1, event="E-TEST-0001", club="C-TEST-0001", games="unreadable"),
        match_row(2, submitted_via="app", submitter="S-tEst_00-01x9", submitter_team=""),
        match_row(3, submitter=player(8), submitter_team="", confirmed_by=player(7)),
    ]
    players = {player(number) for number in (1, 2, 3, 4, 7, 8)}
    matches = {match_id(number) for number in (1, 2, 3)}
    others = {"E-TEST-0001", "C-TEST-0001", "S-tEst_00-01x9"}
    assert codes_in(csv_bytes(*rows)) == players | matches | others


@pytest.mark.parametrize(
    "column", ["event", "club", "team_a", "team_b", "confirmed_by", "submitter"]
)
def test_a_code_column_with_something_else_is_refused(column: str) -> None:
    with pytest.raises(InputError, match=column) as error:
        codes_in(csv_bytes(match_row(1, **{column: "Zebra"})))
    assert "Zebra" not in str(error.value)


def test_the_schedule_is_written_in_order_of_play_with_its_ten_columns() -> None:
    text = schedule_csv(parse_schedule(csv_bytes(*MIXED_ROWS))).decode()
    assert text.splitlines() == [
        ",".join(SCHEDULE_COLUMNS),
        f"{match_id(3)},2027-03-10,,0,singles,rally,11,3,{player(1)},{player(9)}",
        f"{match_id(1)},2027-03-14,,0,doubles,side_out,15,1,"
        f"{player(1)};{player(2)},{player(3)};{player(4)}",
        f"{match_id(2)},2027-03-14,2027-03-14T18:30:00-05:00,1,doubles,side_out,11,3,"
        f"{player(1)};{player(2)},{player(3)};{player(4)}",
    ]
