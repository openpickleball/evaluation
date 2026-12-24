# SPDX-License-Identifier: AGPL-3.0-or-later
"""The comparison with no burn-in, beside the published groups of experience.

A reader who knows how many matches of a group one side declined can subtract the group
from this comparison. So each group is counted by itself.
"""

from dataclasses import replace

import pytest
from open_engine import Match

from conftest import engine_match, match_id
from open_evaluation.cycle_data import CycleData
from open_evaluation.information import Declined
from score_data import NO_CANDIDATE
from test_hidden_groups import of_table
from test_information import cycle_with, flat, informed, without

SIDES = ("candidate", "locked")


def crowd(first: int, code: int, count: int, day: int) -> list[Match]:
    """Matches of four players each, whom no other match of this day's crowd has."""
    return [
        engine_match(
            code + n,
            day=day + (n % 20 if day > 10 else 0),
            a=(first + 4 * n, first + 4 * n + 1),
            b=(first + 4 * n + 2, first + 4 * n + 3),
        )
        for n in range(count)
    ]


def declined(side: str, none: int, few: int, enough: int) -> CycleData:
    """What one side declined of 40 matches of newcomers, 40 of players with one, and 60 more."""
    ledger = [engine_match(number, day=number) for number in range(5)]
    ledger += crowd(2000, 500, 40, day=5)
    ledger += crowd(1000, 300, 40, day=12) + crowd(2000, 600, 40, day=12)
    ledger += [engine_match(100 + n, day=11 + n % 29) for n in range(60)]
    sides = {one: flat(ledger, 0.6, 0.8) for one in SIDES}
    left_out = [
        match_id(first + n)
        for first, count in ((300, none), (600, few), (100, enough))
        for n in range(count)
    ]
    for name in left_out:
        # Another chance, so that a mean over one of these matches would show it.
        for one in SIDES:
            sides[one][name] = replace(sides[one][name], win_probability=0.3)
        sides[side] = without(sides[side], name)
    return cycle_with(ledger, plan=replace(NO_CANDIDATE, rule="parameter-set"), **sides)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize(
    ("none", "few", "enough", "shown"),
    [
        (0, 0, 0, True),
        (20, 0, 0, True),
        (20, 20, 20, True),
        (15, 5, 0, False),
        (5, 15, 0, False),
        (20, 1, 0, False),
        (0, 20, 19, False),
    ],
)
def test_a_few_declined_matches_of_any_group_hide_the_metrics(
    side: str, none: int, few: int, enough: int, shown: bool
) -> None:
    found = informed(declined(side, none, few, enough))
    measures = of_table(found, "no_burn_in")
    assert {one.estimate.matches for one in measures} == {140 - none - few - enough}
    assert {one.withheld for one in measures} == {not shown}
    assert {one.estimate.value is not None for one in measures} == {shown}


@pytest.mark.parametrize("side", SIDES)
def test_the_comparison_is_on_the_matches_that_both_sides_predicted(side: str) -> None:
    found = informed(declined(side, 20, 20, 20))
    counts = {"candidate": 0, "locked": 0} | {side: 60}
    assert found.no_burn_in_declined == Declined(**counts)
    brier = [one for one in of_table(found, "no_burn_in") if one.measure == "brier"]
    assert [one.estimate.matches for one in brier] == [80, 80, 80]
    # Team A won each match at a chance of 0.8. The declined ones had 0.3.
    assert [one.estimate.value for one in brier] == pytest.approx([0.04, 0.04, 0])
