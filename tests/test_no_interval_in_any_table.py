# SPDX-License-Identifier: AGPL-3.0-or-later
"""No table has a two-way interval when all matches are on 3 dates (METHOD.md, section 7).

test_single_dates_public.py checks the same for the date interval.
"""

import csv
import io
from collections import Counter
from collections.abc import Iterator

import pytest
from open_engine import MatchType

import few_matches
from few_matches import Published, Publisher
from open_evaluation import intervals
from score_repo import ScorePlace, copy_scoring
from segment_data import Played, club
from test_single_dates_public import Case, built

TABLES = {
    *("rows.csv", "differences.csv", "segments.csv"),
    *("experience", "live_frozen", "match_type", "month", "break", "exact_share", "no_burn_in"),
}


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        patch.setattr(few_matches, "FEW", 100)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("tables")))


def on_three_dates(publisher: Publisher) -> Published:
    """Every date has enough matches, so that nearly every group is shown."""
    kinds = {"kind": MatchType.TOURNAMENT, "club": club(1)}
    played = [
        Played(day=day, won=n % 5 > 0, **chosen)
        for day in (12, 20, 32)
        for chosen in ({}, kinds)
        for n in range(40)
    ]
    return publisher(built(Case(played), candidate=True))


def two_way(found: Published) -> tuple[Counter[str], Counter[str]]:
    """For each table with a two-way column, the lines with a value and those with an interval."""
    shown, given = Counter(), Counter()
    for name, text in found.files.items():
        if not name.endswith(".csv"):
            continue
        for line in csv.DictReader(io.StringIO(text)):
            if "two_way_low" in line:
                table = line["table"] if name == "information.csv" else name
                shown[table] += bool(line["value"])
                given[table] += bool(line["two_way_low"] or line["two_way_high"])
    return shown, given


def test_no_table_has_a_two_way_interval_on_three_dates(publisher: Publisher) -> None:
    shown, given = two_way(on_three_dates(publisher))
    assert +given == {}
    assert {table for table in TABLES if not shown[table]} == set()


def test_without_the_rule_each_of_these_tables_has_one(
    publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(intervals, "SINGLE_DATES", 1)
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 1)
    _, given = two_way(on_three_dates(publisher))
    assert {table for table in TABLES if not given[table]} == set()
