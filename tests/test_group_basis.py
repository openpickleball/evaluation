# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which matches the numbers of a group are on: at least 100, with at least 20 different players.

METHOD.md, sections 3 and 7.
"""

from collections.abc import Mapping
from dataclasses import replace

import pytest

from group_data import grouped, with_players
from open_evaluation.cycle_data import CycleData
from open_evaluation.eligibility import RALLY_DOUBLES, SIDE_OUT_SINGLES, Group
from open_evaluation.group_results import build_group_results
from open_evaluation.information import published_results
from open_evaluation.play_checks import build_play_checks
from open_evaluation.rows import Table
from open_evaluation.withheld import DEFAULTS
from report_data import COUNTS, FEW, result_of
from segment_data import Played, many_submitters
from test_cycle_report import part, report

MIXED = [
    Played(chance=0.7 if n % 4 else 0.3, default=0.6 if n % 3 else 0.4, won=n % 5 > 0)
    for n in range(300)
]


def declined(many: int, scored: int = 120) -> CycleData:
    """Singles of which the engine's defaults declined the first ones."""
    played = [replace(one, default=None) if n < many else one for n, one in enumerate(MIXED)]
    return grouped({SIDE_OUT_SINGLES: played[:scored]})


def tables(data: CycleData) -> Mapping[Group, Table | None]:
    return {one.group: one.table for one in build_group_results(data, FEW)}


def rows_of_wins(data: CycleData) -> list[Mapping[str, int]]:
    """What the package itself says that the groups publish."""
    return published_results(data)[len(published_results(replace(data, groups=()))) :]


@pytest.mark.parametrize(
    ("many", "common", "hidden"),
    [
        (0, 120, False),
        (19, 120, True),
        (20, 100, False),
        (21, 120, True),
        (100, 120, True),
        (120, 120, True),
    ],
)
def test_the_table_is_never_on_fewer_than_100_matches(many: int, common: int, hidden: bool) -> None:
    data = declined(many)
    table = tables(data)[SIDE_OUT_SINGLES]
    assert len(table.common) == common
    row = next(row for row in table.rows if row.name == DEFAULTS)
    assert (row.metrics["brier"].value is None) is hidden
    assert row.metrics["brier"].matches == 120 - many
    own = rows_of_wins(data)
    assert len(own) == 2 - hidden
    assert {len(one) for one in own} == {common}


@pytest.mark.parametrize("group", [SIDE_OUT_SINGLES, RALLY_DOUBLES])
@pytest.mark.parametrize(("players", "shown"), [(4, False), (19, False), (20, True), (21, True)])
def test_a_group_needs_20_different_players(group: Group, players: int, shown: bool) -> None:
    data = with_players(grouped({group: MIXED[:120]}), group, players)
    assert (tables(data)[group] is not None) is shown
    assert bool(rows_of_wins(data)) is shown


def test_two_players_who_meet_100_times_have_no_numbers() -> None:
    data = with_players(grouped({SIDE_OUT_SINGLES: MIXED[:100]}), SIDE_OUT_SINGLES, 2)
    assert tables(data)[SIDE_OUT_SINGLES] is None
    text = part(report(result_of(data)), "Singles and rally matches")
    assert "\n### " not in text
    assert "| Side-out singles | 100 | 100 | 100 |" in text


def test_the_players_of_the_matches_that_are_left_count() -> None:
    # The defaults decline every match of one of the ten pairs, so 18 players are left.
    played = [replace(one, default=None) if n % 10 == 9 else one for n, one in enumerate(MIXED)]
    data = grouped({SIDE_OUT_SINGLES: played})
    table = tables(data)[SIDE_OUT_SINGLES]
    assert len(table.common) == 300
    assert next(row for row in table.rows if row.name == DEFAULTS).metrics["brier"].withheld
    assert "fewer than 20 different players" in told(data)


def test_a_group_with_too_few_players_takes_no_share_away() -> None:
    # Players submitted 110 of the 120 singles. With no number of singles, nothing is subtracted.
    singles = [Played(submitter="A" if n < 110 else None) for n in range(120)]
    data = grouped({SIDE_OUT_SINGLES: singles}, [Played(submitter="A")] * 60)

    def withheld(one: CycleData) -> str | None:
        return build_play_checks(many_submitters(one), COUNTS).submitting_team.withheld

    assert withheld(data) == "few_apart"
    assert withheld(with_players(data, SIDE_OUT_SINGLES, 19)) is None


# What the report says of the engine's defaults.


def told(data: CycleData) -> str:
    text = part(report(result_of(data)), "Singles and rally matches")
    return next(line for line in text.splitlines() if line.startswith("Matches: "))


def test_the_report_gives_the_true_reason_for_counts_only() -> None:
    few = told(declined(5))
    assert "predicted 115 of them" in few and "the few that they declined" in few
    left = told(declined(50))
    assert left.startswith("Matches: 120. ") and "predicted 70 of them" in left
    assert "fewer than 100 matches" in left and "the few that" not in left
    none = told(declined(120))
    assert none.startswith("Matches: 120. ") and "predicted none of them" in none
    assert "counts only" not in told(declined(0))
