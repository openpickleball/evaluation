# SPDX-License-Identifier: AGPL-3.0-or-later
"""The candidate's comparison with no burn-in says what each side declined of its own set."""

import csv
import io
from collections.abc import Collection
from dataclasses import replace

from conftest import engine_match, match_id
from open_evaluation.cycle_data import CycleData
from open_evaluation.report_csv import csv_files
from report_data import result_of, with_candidate
from score_data import NO_CANDIDATE
from test_cycle_report import part, report
from test_information import cycle_with, flat, informed, without

TITLE = "### The candidate with no minimum of earlier matches"


def declined_by(candidate: Collection[int], locked: Collection[int]) -> CycleData:
    """Sixty matches of the window and five before it, less what each side declined."""
    ledger = [engine_match(number, day=number) for number in range(5)]
    ledger += [engine_match(100 + n, day=11 + n % 29) for n in range(60)]
    sides = []
    for numbers in (candidate, locked):
        side = flat(ledger, 0.6, 0.8)
        for number in numbers:
            side = without(side, match_id(number))
        sides.append(side)
    return cycle_with(
        ledger,
        plan=replace(NO_CANDIDATE, rule="parameter-set"),
        candidate=sides[0],
        locked=sides[1],
    )


def test_both_counts_are_beside_the_table() -> None:
    # Both sides declined match 130, which is in neither count, and match 2 is history.
    data = declined_by([2, *range(100, 123), 130], [*range(123, 144)])
    base = result_of(replace(data, plan=NO_CANDIDATE, candidate=None))
    result = with_candidate(replace(base, information=informed(data)))
    section = part(report(result), "For information only").split(TITLE)[1].split("###")[0]
    assert "that the candidate declined: 23" in section
    assert "the locked release declined: 20" in section
    rows = csv.DictReader(io.StringIO(csv_files(result)["information.csv"]))
    found = {one["measure"]: one["count"] for one in rows if one["table"] == "no_burn_in"}
    assert (found["candidate_declined"], found["locked_declined"]) == ("23", "20")
    assert found["brier"] == str(60 - 23 - 21)
