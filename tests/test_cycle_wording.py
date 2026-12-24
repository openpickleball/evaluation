# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the report must not say, or must say beside a number."""

import csv
import io
import re
from dataclasses import replace

import pytest

from open_evaluation.candidate_sections import Section
from open_evaluation.criteria import CapResult
from open_evaluation.cycle_result import CycleResult
from open_evaluation.deviations import LateExport
from open_evaluation.information import BinTable
from open_evaluation.intervals import Interval
from open_evaluation.report_csv import CSV_FILES
from open_evaluation.report_numbers import interval, number
from open_evaluation.report_text import escape_outside
from report_data import DUE, deviation, result_of, with_candidate
from test_cycle_report import part, render, report

AS_THE_RESULT = (
    r"result stands with",
    r"[Nn]o deviation was found",
    r"(?<!nothing is )(?<!It )(?<!of them )\bdecides\b(?! (?:nothing|anything))",
    r"[Tt]he cycle's (?:one )?result",
    r"\bmust be above\b",
    r"\bcandidate (?:ships|passes|passed|stayed|broke|was not worse)\b",
)


@pytest.fixture(scope="module")
def result() -> CycleResult:
    return result_of()


@pytest.mark.parametrize("rule", [None, "feature", "parameter-set"])
@pytest.mark.parametrize("rerun", [False, True])
def test_a_deviation_never_speaks_as_the_cycles_result(
    result: CycleResult, rule: str | None, rerun: bool
) -> None:
    one = result if rule is None else with_candidate(result, rule, reason="Why.")
    changes = {"differences": (), "locked_result_exists": True} if rerun else {}
    late = replace(result.deviations, history_added=2)
    for run in (deviation(one, **changes), deviation(one, deviations=late, **changes)):
        text = report(run)
        for words in AS_THE_RESULT:
            found = re.search(rf"[^.]*{words}[^.]*", text)
            assert found is None, found and found[0]
        assert "evidence only" in part(text, "Deviations")
        assert "at the top" in part(text, "Deviations")
    assert "No other deviation was found." in part(report(deviation(one)), "Deviations")


@pytest.mark.parametrize("caps", ["within", "broken"])
def test_a_deviation_gives_the_bare_result_of_the_cap_check(
    result: CycleResult, caps: CapResult
) -> None:
    section = Section("Change caps", "Text.", {}, {}, caps)
    run = deviation(with_candidate(result), sections=(section,))
    assert f"\nResult of the change-cap check: {caps}.\n" in part(report(run), "Criteria")


def test_a_web_address_with_no_scheme_is_no_link() -> None:
    assert escape_outside("see www.example.org") == "see www\\. example.org"
    assert escape_outside("WWW. example.org") == "WWW\\. example.org"
    assert escape_outside("see www.") == "see www\\."


def test_a_deviation_with_no_recorded_reason_says_so(result: CycleResult) -> None:
    days = (DUE.date(),)
    for changes in (
        {"missed_mondays": days},
        {"late_export": LateExport(DUE, DUE.replace(hour=15))},
        {"missed_expiry_days": days},
    ):
        run = replace(result, deviations=replace(result.deviations, **changes))
        items = [
            line for line in part(report(run), "Deviations").splitlines() if line.startswith("- ")
        ]
        assert len(items) == 1
        assert items[0].endswith("No reason is recorded")


def test_the_files_of_a_deviation_say_what_they_are(result: CycleResult) -> None:
    for run, words in ((result, "locked"), (deviation(result, deviation_number=3), "deviation 3")):
        files = render(run)
        for name in CSV_FILES:
            rows = list(csv.DictReader(io.StringIO(files[name])))
            assert {row["run"] for row in rows} == {words}, name
        for name in ("reliability.svg", "differences.svg"):
            assert ("Deviation run 3, evidence only" in files[name]) is run.is_deviation


def test_one_gain_is_not_said_to_be_enough_for_the_rule(result: CycleResult) -> None:
    text = part(report(with_candidate(result)), "Criteria")
    assert "enough for the gain criterion" in text
    assert "the third row must pass too" in text
    assert "gain" not in part(report(with_candidate(result, "feature", reason="Why.")), "Criteria")


def test_a_text_fits_the_number_of_tables_and_bins(result: CycleResult) -> None:
    assert "in one of the two tables above" in report(result)
    counts = replace(result.counts, unconfirmed_window_matches=())
    text = report(replace(result, checks=replace(result.checks, counts=counts)))
    assert "They are also in the table above." in text
    first, *others = result.information.reliability
    one = BinTable(first.side, first.predicts, first.bins[0].bin.count, first.bins[:1])
    information = replace(result.information, reliability=(one, *others))
    text = report(replace(result, information=information))
    assert "Of the 1" not in text
    assert "Bins with matches: 1." in text


def test_a_number_that_rounds_to_zero_has_no_sign() -> None:
    assert number(-0.00004, signed=True) == "0.0000"
    assert number(-0.00004) == "0.0000"
    assert number(0.00004, signed=True) == "0.0000"
    assert number(-0.00006, signed=True) == "-0.0001"
    assert interval(Interval(0, -0.00001, 0.2), signed=True) == "[0.0000, +0.2000]"


def test_the_baselines_explain_their_words(result: CycleResult) -> None:
    text = part(report(result), "The locked release against the baselines")
    for words in ("unrounded", "`differences.csv`", "Tuned means", "calibrated means"):
        assert words in text
