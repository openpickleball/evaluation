# SPDX-License-Identifier: AGPL-3.0-or-later
import csv
import io
from dataclasses import replace

import pytest

from few_matches import few_cycle
from open_evaluation.cycle_result import CycleResult
from open_evaluation.information import Measure
from open_evaluation.quartiles import Quartiles
from open_evaluation.report_csv import CSV_FILES, csv_files
from open_evaluation.rows import Estimate
from open_evaluation.stability import Checkpoint, Settling
from report_data import result_of, with_candidate


@pytest.fixture(scope="module")
def result() -> CycleResult:
    return result_of()


def read(text: str) -> list[dict[str, str]]:
    rows = list(csv.DictReader(io.StringIO(text), strict=True))
    assert all(None not in row and None not in row.values() for row in rows)
    return rows


def test_every_file_reads_back(result: CycleResult) -> None:
    for one in (result, with_candidate(result)):
        files = csv_files(one)
        assert tuple(files) == CSV_FILES
        assert all(read(text) for text in files.values())


def test_the_rows_keep_every_digit() -> None:
    result = result_of(few_cycle(60))  # on 30 dates, so that there are intervals
    rows = {
        (row["set"], row["row"], row["metric"]): row for row in read(csv_files(result)["rows.csv"])
    }
    expected = result.table.rows[0].metrics["brier"]
    found = rows["common", "Locked release", "brier"]
    assert float(found["value"]) == expected.value
    assert float(found["two_way_low"]) == expected.two_way.low
    assert float(found["by_date_high"]) == expected.by_date.high
    assert int(found["matches"]) == expected.matches
    assert ("common", "Higher-rated team wins", "log_loss") not in rows


def test_the_differences_say_which_way_they_go(result: CycleResult) -> None:
    rows = read(csv_files(with_candidate(result))["differences.csv"])
    elo = next(row for row in rows if row["row"].startswith("Elo, tuned and"))
    assert elo["difference"] == "row minus locked release"
    candidate = [row for row in rows if row["row"] == "Candidate"]
    assert {row["difference"] for row in candidate} == {"locked release minus candidate"}
    assert {row["metric"]: float(row["value"]) for row in candidate} == {
        "brier": 0.004,
        "log_loss": 0.01,
    }
    sets = {row["set"] for row in read(csv_files(with_candidate(result))["rows.csv"])}
    assert sets == {"common", "both predicted"}


def test_the_bins_are_in_two_files(result: CycleResult) -> None:
    files = csv_files(result)
    chances, shares = read(files["reliability.csv"]), read(files["point-share.csv"])
    assert {row["row"] for row in chances} > {"Locked release"}
    assert {row["row"] for row in shares} == {"Locked release"}
    assert sum(int(row["matches"]) for row in shares) == len(result.data.scored)
    assert (chances[0]["from"], chances[0]["to"]) == ("0.5", "0.6")


def test_a_hidden_number_is_nowhere_in_the_information(result: CycleResult) -> None:
    measures = (
        Measure("month", "2027-03", "Locked release", "brier", Estimate(7, None, None, None)),
        Measure(
            "month", "2027-04", "Locked release", "brier", Estimate(25, None, None, None), True
        ),
        Measure("month", "2027-05", "Locked release", "brier", Estimate(0, None, None, None)),
    )
    given = replace(result, information=replace(result.information, measures=measures))
    rows = [row for row in read(csv_files(given)["information.csv"]) if row["table"] == "month"]
    assert [(row["count"], row["value"], row["hidden"]) for row in rows] == [
        ("7", "", "fewer than 20"),
        ("25", "", "withheld"),
        ("0", "", ""),
    ]


def test_quartiles_are_the_only_percentiles(result: CycleResult) -> None:
    spread = Quartiles(20, 0.1, 0.2, 0.3)
    settling = Settling(20, (Checkpoint(5, spread),), None)
    given = replace(result, information=replace(result.information, settling=settling))
    rows = read(csv_files(given)["information.csv"])
    found = {(row["table"], row["group"], row["measure"]): row for row in rows}
    after = found["settling", "after match 5", "distance_from_later_level"]
    assert [after[key] for key in ("count", "q1", "median", "q3")] == ["20", "0.1", "0.2", "0.3"]
    # Too few players settled, so how many did not is left out too.
    assert found["settling", "", "matches_to_settle"]["hidden"] == "fewer than 20"
    assert ("settling", "", "never_settled") not in found
    small = {
        (row["table"], row["measure"]): row for row in read(csv_files(result)["information.csv"])
    }
    for key in (("settling", "distance_from_later_level"), ("submitters", "matches")):
        assert (small[key]["count"], small[key]["hidden"]) == ("", "fewer than 20")


def test_every_count_of_chains_is_there(result: CycleResult) -> None:
    rows = read(csv_files(result)["chains.csv"])
    found = {
        (row["kind"], row["state"], row["submitted_via"], row["has_event"]): row["chains"]
        for row in rows
    }
    assert found["withheld", "moderator_voided", "", ""] == "1"
    assert found["withheld", "pending", "", ""] == "0"
    assert found["unconfirmed", "pending", "user", "false"] == "31"
    assert found["unconfirmed", "disputed", "app", "true"] == "32"
    assert found["corrected", "", "", ""] == "33"
    assert found["disputed", "disputed", "", ""] == "29"
