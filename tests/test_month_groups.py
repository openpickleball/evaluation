# SPDX-License-Identifier: AGPL-3.0-or-later
"""The months are those of the cycle's own window, and they make up the scored set.

The previous cycle's report covers the months before it. A month in both reports could
be subtracted, and the few matches in only one of the two would give their results.
"""

import csv
import io
from dataclasses import replace
from datetime import timedelta

import pytest
from open_engine import Match

from conftest import engine_match
from open_evaluation.cycle_data import build_cycle_data
from open_evaluation.information import Information
from open_evaluation.report_csv import csv_files
from report_data import result_of
from score_data import CFG, LOCK, NO_CANDIDATE, STOP, records_of
from test_cycle_report import part, report
from test_hidden_groups import of_table, shown_groups
from test_information import cycle_with, informed


def months_with(history: int, before_lock: int, after_lock: int, april: int) -> list[Match]:
    """January's five matches of burn-in and so many more, then March and April.

    The lock date is 11 March, day 10, and the window ends on 10 April, day 40.
    """
    counts = ((-50, history + 5), (3, before_lock), (11, after_lock), (31, april))
    return [
        engine_match(100 * place + number, day=first + number % 8)
        for place, (first, count) in enumerate(counts)
        for number in range(count)
    ]


def counts_of(found: Information) -> dict[str, int]:
    return {one.group: one.estimate.matches for one in of_table(found, "month")}


@pytest.mark.parametrize("before_lock", [0, 5, 21])
def test_no_month_of_the_history_is_in_the_table(before_lock: int) -> None:
    found = informed(cycle_with(months_with(20, before_lock, 22, 23)))
    assert counts_of(found) == {"2027-03": 22, "2027-04": 23}
    assert shown_groups(of_table(found, "month")) == {"2027-03", "2027-04"}


@pytest.mark.parametrize("before_lock", [0, 5, 30])
@pytest.mark.parametrize(("after_lock", "april"), [(3, 40), (40, 3), (25, 30), (12, 6)])
def test_the_scored_set_less_the_shown_months_is_no_small_group(
    before_lock: int, after_lock: int, april: int
) -> None:
    data = cycle_with(months_with(20, before_lock, after_lock, april))
    found = informed(data)
    counts = counts_of(found)
    assert sum(counts.values()) == len(data.scored)
    shown = shown_groups(of_table(found, "month"))
    left = len(data.scored) - sum(counts[group] for group in shown)
    # With no month shown, what is left is the published total itself.
    assert left == 0 or left >= 20 or not shown


def test_a_small_month_withholds_the_smallest_shown_one() -> None:
    measures = of_table(informed(cycle_with(months_with(20, 21, 3, 30))), "month")
    assert shown_groups(measures) == set()
    assert {one.group for one in measures if one.withheld} == {"2027-04"}


def test_a_small_month_withholds_one_other_and_no_more() -> None:
    ledger = months_with(20, 0, 25, 30)
    ledger += [engine_match(400 + number, day=62) for number in range(3)]
    data = build_cycle_data(
        records_of(ledger),
        lock_date=LOCK,
        stop=STOP + timedelta(days=40),
        cfg=CFG,
        plan=NO_CANDIDATE,
        wheel=None,
    )
    found = informed(data)
    assert counts_of(found) == {"2027-03": 25, "2027-04": 30, "2027-05": 3}
    measures = of_table(found, "month")
    assert shown_groups(measures) == {"2027-04"}
    assert {one.group for one in measures if one.withheld} == {"2027-03"}


def test_the_report_and_its_csv_have_the_windows_months_only() -> None:
    base = result_of()
    data = cycle_with(months_with(20, 21, 22, 23))
    result = replace(base, information=informed(data))
    section = part(report(result), "For information only").split("### By month")[1].split("###")[0]
    rows = [line for line in section.splitlines() if line.startswith("| 2")]
    assert [row.split(" | ")[:2] for row in rows] == [["| 2027-03", "22"], ["| 2027-04", "23"]]
    assert "history" not in section
    lines = csv.DictReader(io.StringIO(csv_files(result)["information.csv"]))
    assert {one["group"] for one in lines if one["table"] == "month"} == {"2027-03", "2027-04"}
