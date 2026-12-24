# SPDX-License-Identifier: AGPL-3.0-or-later
"""What two reports say of how ratings settle does not tell whether one player's did.

The players with 30 matches of one cycle are all there in the next one, so an exact
number of them in both reports gives the answer for a player who came in between.
"""

import csv
import io
import re
from dataclasses import replace

from open_evaluation.cycle_result import CycleResult
from open_evaluation.report_csv import csv_files
from open_evaluation.stability import settling_of
from report_data import result_of
from test_cycle_report import part, report

PLAYERS = 40


def with_players(never: int) -> CycleResult:
    """A report on 40 players, of whom so many settle only in their last ten matches."""
    settled = [4.0] * 40
    late = [5.0] * 30 + [4.0] * 10
    paths = {f"player {n}": late if n < never else settled for n in range(PLAYERS)}
    result = result_of()
    return replace(result, information=replace(result.information, settling=settling_of(paths)))


def section_of(result: CycleResult) -> str:
    text = part(report(result), "For information only")
    return text.split("### How fast ratings settle")[1].split("###")[0]


def test_the_report_has_no_count_or_share_of_the_players_who_settled() -> None:
    for never in (0, 1, 7):
        text = section_of(with_players(never))
        assert "Players within" not in text
        assert "%" not in text
        assert re.search(rf"\b(?:{never}|{PLAYERS - never}) of the players", text) is None
        assert f"{PLAYERS} players" in text


def test_the_text_is_the_same_whether_one_player_settled_or_not() -> None:
    # The quartiles of 40 players do not move with one of them here.
    assert section_of(with_players(0)) == section_of(with_players(1))


def test_the_csv_has_no_count_or_share_of_the_players_who_settled() -> None:
    def rows(never: int) -> list[dict[str, str]]:
        text = csv_files(with_players(never))["information.csv"]
        return [one for one in csv.DictReader(io.StringIO(text)) if one["table"] == "settling"]

    assert {one["measure"] for one in rows(1)} == {
        "distance_from_later_level",
        "matches_to_settle",
    }
    assert all(one["value"] == "" for one in rows(1))
    distances = [one for one in rows(1) if one["measure"] == "distance_from_later_level"]
    assert {one["count"] for one in distances} == {str(PLAYERS)}
    # The number of players that these quartiles are over would be the number who settled.
    assert rows(0) == rows(1)
