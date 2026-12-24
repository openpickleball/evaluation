# SPDX-License-Identifier: AGPL-3.0-or-later
"""A few declined matches hide the candidate's comparison with no burn-in."""

import csv
import io
from dataclasses import replace

import pytest

from conftest import engine_match, match_id
from open_evaluation.report_csv import csv_files
from report_data import result_of, with_candidate
from score_data import NO_CANDIDATE
from test_cycle_report import part, report
from test_declined_no_burn_in import TITLE, declined_by
from test_hidden_groups import of_table
from test_information import cycle_with, flat, informed, without


@pytest.mark.parametrize(
    ("candidate", "locked", "shown"),
    [(0, 0, True), (20, 20, True), (1, 0, False), (19, 0, False), (0, 1, False), (20, 19, False)],
)
def test_one_to_nineteen_declined_matches_of_a_side_hide_its_metrics(
    candidate: int, locked: int, shown: bool
) -> None:
    data = declined_by(range(100, 100 + candidate), range(125, 125 + locked))
    found = informed(data)
    measures = of_table(found, "no_burn_in")
    assert len(measures) == 6
    assert {one.estimate.matches for one in measures} == {60 - candidate - locked}
    assert all((one.estimate.value is not None) is shown for one in measures)
    assert all(one.withheld is not shown for one in measures)
    base = result_of(replace(data, plan=NO_CANDIDATE, candidate=None))
    result = with_candidate(replace(base, information=found))
    section = part(report(result), "For information only").split(TITLE)[1].split("###")[0]
    assert ("withheld" in section) is not shown
    assert f"that the candidate declined: {candidate}" in section
    rows = csv.DictReader(io.StringIO(csv_files(result)["information.csv"]))
    hidden = {
        one["hidden"]
        for one in rows
        if one["table"] == "no_burn_in" and not one["measure"].endswith("declined")
    }
    assert hidden == ({""} if shown else {"withheld"})


@pytest.mark.parametrize("side", ["candidate", "locked"])
@pytest.mark.parametrize(
    ("scored", "newer", "shown"),
    [(20, 0, True), (0, 20, True), (20, 20, True), (19, 1, False), (1, 19, False), (20, 1, False)],
)
def test_the_scored_part_and_the_rest_are_each_no_small_group(
    side: str, scored: int, newer: int, shown: bool
) -> None:
    """The scored set has a table of its own, so the two parts can be told apart."""
    ledger = [engine_match(number, day=number) for number in range(5)]
    ledger += [engine_match(100 + n, day=11 + n % 29) for n in range(60)]
    crowd = [range(1000 + 4 * n, 1004 + 4 * n) for n in range(40)]
    ledger += [
        engine_match(300 + n, day=12 + n % 20, a=tuple(four[:2]), b=tuple(four[2:]))
        for n, four in enumerate(crowd)
    ]
    sides = {"candidate": flat(ledger, 0.6, 0.8), "locked": flat(ledger, 0.6, 0.8)}
    for number in (*range(100, 100 + scored), *range(300, 300 + newer)):
        sides[side] = without(sides[side], match_id(number))
    data = cycle_with(ledger, plan=replace(NO_CANDIDATE, rule="parameter-set"), **sides)
    measures = of_table(informed(data), "no_burn_in")
    assert {one.estimate.matches for one in measures} == {100 - scored - newer}
    assert {one.withheld for one in measures} == {not shown}
    assert {one.estimate.value is not None for one in measures} == {shown}
