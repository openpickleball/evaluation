# SPDX-License-Identifier: AGPL-3.0-or-later
"""The plain-language range of the favourite's wins stays within what a share can be."""

import csv
import io
from dataclasses import replace

import pytest

from open_evaluation.cycle_result import CycleResult
from open_evaluation.intervals import Interval
from open_evaluation.report_csv import csv_files
from report_data import result_of
from test_cycle_report import part, report


def with_accuracy(value: float, low: float, high: float) -> CycleResult:
    result = result_of()
    first, *others = result.table.rows
    found = replace(first.metrics["accuracy"], value=value, two_way=Interval(value, low, high))
    row = replace(first, metrics={**first.metrics, "accuracy": found})
    return replace(result, table=replace(result.table, rows=(row, *others)))


@pytest.mark.parametrize(
    ("value", "low", "high", "words"),
    [
        (0.95, 0.857, 1.043, "from 85.7% to 100.0%."),
        (0.05, -0.043, 0.143, "from 0.0% to 14.3%."),
        (0.6, 0.55, 0.65, "from 55.0% to 65.0%."),
    ],
)
def test_the_range_in_the_summary_is_a_share(
    value: float, low: float, high: float, words: str
) -> None:
    result = with_accuracy(value, low, high)
    assert words in part(report(result), "In plain language")
    # The tables and the CSV files keep the interval as it was computed.
    assert f"[{low:.4f}, {high:.4f}]" in part(
        report(result), "The locked release against the baselines"
    )
    rows = csv.DictReader(io.StringIO(csv_files(result)["rows.csv"]))
    row = next(one for one in rows if (one["row"], one["metric"]) == ("Locked release", "accuracy"))
    assert (float(row["two_way_low"]), float(row["two_way_high"])) == (low, high)
