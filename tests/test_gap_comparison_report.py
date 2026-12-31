# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a report says of the comparison with the players' own estimates, for each result."""

import re
from dataclasses import replace

import pytest

from open_evaluation.cycle_report import render
from open_evaluation.cycle_result import CycleResult
from open_evaluation.gap_comparison import GapComparison, GapPair, GapSeries, NoComparison
from open_evaluation.gap_comparison_report import TITLE
from open_evaluation.intervals import Interval
from open_evaluation.rating_gap import GapReading, Outcome, read_rule
from report_data import deviation, result_of
from score_data import cycle_of, small_ledger
from test_cycle_report import headings, part

ONLY_LARGE = (
    "This comparison finds only large misses. At the widest interval that gives a verdict, the "
    "measured share has to be below about 63% or above about 86%."
)
SHARE = re.compile(r"[0-9.]+%")


@pytest.fixture(scope="module")
def plain() -> CycleResult:
    return result_of()


def reading(
    main: Interval | None, check: float | None, players: int = 412, usable: int = 3456
) -> GapReading:
    return GapReading(players, usable, main, check, read_rule(players, usable, main, check))


def compared(found: GapReading, **changes: object) -> GapComparison:
    fields = {"shows_ends": True, "average_estimate": 3.86, "average_rating": 3.44} | changes
    return GapComparison(reading=found, **fields)


def text_of(result: CycleResult) -> str:
    """The part of the report, which is the last one for information only."""
    text = part(render(result)["report.md"], "For information only")
    assert headings(text, 3)[-1] == TITLE
    return text.partition(f"### {TITLE}\n")[2]


def shown(plain: CycleResult, found: GapReading, **changes: object) -> str:
    text = text_of(replace(plain, gap=compared(found, **changes), gap_series=GapSeries()))
    assert f"**Result: {found.outcome}.**" in text
    return text


def test_not_enough_data_has_the_two_counts_and_no_share(plain: CycleResult) -> None:
    wide = Interval(0.7449, 0.6612, 0.8123)
    text = shown(plain, reading(wide, 0.7123, players=85, usable=935))
    assert "- Players with an estimate and at least 10 counted matches: 85" in text
    assert "- Usable matches: 935" in text
    # The first paragraph has the share that a gap of one point is taken to mean.
    _, _, after = text.partition("**Result:")
    assert SHARE.findall(after.replace("95% interval", "")) == []
    assert ONLY_LARGE not in text
    for number in ("0.12", "400", "2,500"):
        assert number in after


def test_calculations_that_disagree_have_both_shares(plain: CycleResult) -> None:
    text = shown(plain, reading(Interval(0.7449, 0.7012, 0.7871), 0.6123))
    assert "The stronger team won 74% of the points, with a 95% interval from 70% to 79%." in text
    assert "The check, which uses no rating, gives 61%." in text
    assert "The two differ by more than 8 points of share, so there is no verdict." in text
    assert ONLY_LARGE in text


def test_a_check_without_a_result_is_said(plain: CycleResult) -> None:
    text = shown(plain, reading(Interval(0.7449, 0.7012, 0.7871), None))
    assert "The check, which uses no rating, has no result, so there is no verdict." in text
    assert "The stronger team won 74% of the points" in text
    assert ONLY_LARGE in text


@pytest.mark.parametrize(
    ("main", "outcome", "says"),
    [
        (
            Interval(0.8449, 0.8012, 0.8871),
            Outcome.ABOVE,
            "The whole interval is above 79% of the points (about 11-3).",
        ),
        (
            Interval(0.6349, 0.6012, 0.6671),
            Outcome.BELOW,
            "The whole interval is below 69% of the points (about 11-5).",
        ),
        (
            Interval(0.7449, 0.7012, 0.7871),
            Outcome.NO_LARGE_MISS,
            "The interval is neither wholly above 79% of the points (about 11-3) nor wholly below "
            "69% (about 11-5).",
        ),
    ],
)
def test_a_verdict_has_its_shares_and_what_it_cannot_find(
    main: Interval, outcome: Outcome, says: str, plain: CycleResult
) -> None:
    text = shown(plain, reading(main, main.estimate - 0.02))
    assert f"**Result: {outcome}.**" in text
    assert says in text
    assert f"won {main.estimate:.0%} of the points, with a 95% interval from {main.low:.0%}" in text
    assert ONLY_LARGE in text
    assert "The unrounded numbers decided the result." in text
    # Only whole percentages are public.
    assert not re.search(r"[0-9]\.[0-9]+%|0\.[0-9]{3}", text)


def test_hidden_ends_leave_the_result(plain: CycleResult) -> None:
    main = Interval(0.8449, 0.8012, 0.8871)
    text = shown(plain, reading(main, 0.83), shows_ends=False)
    assert "The stronger team won 84% of the points." in text
    assert "on fewer than 30 dates" in text
    assert "80%" not in text and "89%" not in text
    assert "above the range" in text


def test_a_reading_says_that_its_numbers_are_in_no_other_file(plain: CycleResult) -> None:
    """The introduction of the whole part names information.csv for its intervals."""
    says = "The numbers of this comparison are only in this report, and not in `information.csv`."
    main = Interval(0.7449, 0.7012, 0.7871)
    for found in (reading(main, 0.74), reading(main, 0.74, players=85)):
        assert says in shown(plain, found)
    none = text_of(replace(plain, gap=GapComparison(why_none="no_file"), gap_series=GapSeries()))
    assert says not in none


def test_the_averages_have_one_decimal_whatever_the_result(plain: CycleResult) -> None:
    says = "The average estimate of these players is 3.9, and the average of their doubles ratings"
    wide = Interval(0.7449, 0.6612, 0.8123)
    for main in (wide, Interval(0.7449, 0.7012, 0.7871)):
        text = shown(plain, reading(main, 0.74))
        assert says in text
        assert "at the stopping date is 3.4." in text
        assert "3.86" not in text and "3.44" not in text
    none = {"average_estimate": None, "average_rating": None}
    text = shown(plain, reading(wide, 0.74, players=85), **none)
    assert "average" not in text


# Why there is none


@pytest.mark.parametrize(
    ("why", "says"),
    [
        ("no_file", "because the export had no `estimates.csv`."),
        ("unreadable", "because the file `estimates.csv` of the export could not be read."),
        ("failed", "because it could not be worked out."),
    ],
)
def test_a_report_says_why_it_has_no_comparison(
    why: NoComparison, says: str, plain: CycleResult
) -> None:
    text = text_of(replace(plain, gap=GapComparison(why_none=why), gap_series=GapSeries()))
    assert f"This report does not have the comparison, {says}" in text
    assert "Result:" not in text and SHARE.findall(text.partition("does not have")[2]) == []


def test_a_cycle_without_a_result_says_that_it_has_no_comparison_either() -> None:
    few = cycle_of(small_ledger())
    fields = {"table": None, "information": None, "groups": ()}
    none = GapComparison(why_none="no_result")
    result = replace(result_of(), data=few, gap=none, gap_series=GapSeries(), **fields)
    sentence = (
        "This report also has no comparison with the players' own estimates, because the cycle "
        "has no result (METHOD.md, section 11)."
    )
    assert sentence in render(result)["report.md"]
    series = GapSeries(reopened=(GapPair(1, 3, Outcome.ABOVE),))
    text = render(replace(result, gap_series=series))["report.md"]
    assert "cycles 1 and 3" in text and "reopened" in text


# Two reports in a row

NOW = "no two official reports in a row are above the range, or below it"


def test_an_official_report_says_when_two_in_a_row_reopen_the_decision(plain: CycleResult) -> None:
    series = GapSeries(
        reopened=(GapPair(1, 2, Outcome.ABOVE), GapPair(4, 6, Outcome.BELOW)),
        waiting=(GapPair(6, 9, Outcome.BELOW, (7, 8)), GapPair(11, 13, Outcome.ABOVE, (12,))),
    )
    text = text_of(replace(plain, gap_series=series))
    assert (
        "**The reports of cycles 1 and 2 are two in a row above the range, so the decision that a "
        "gap of one point is a game of about 11-4 is reopened.**"
    ) in text
    assert "**The reports of cycles 4 and 6 are two in a row below the range, so" in text
    assert (
        "The reports of cycles 6 and 9 are both below the range. Whether they are two in a row "
        "waits for cycles 7 and 8, which have neither an official report nor a declaration that "
        "they ended."
    ) in text
    assert "waits for cycle 12, which has neither an official report nor" in text
    assert "Nothing changes by itself." in text
    assert NOW not in text


def test_without_such_a_pair_the_report_says_so(plain: CycleResult) -> None:
    text = text_of(replace(plain, gap_series=GapSeries()))
    assert NOW in text
    assert "reopened.**" not in text


def test_the_report_of_a_deviation_reopens_nothing(plain: CycleResult) -> None:
    main = Interval(0.8449, 0.8012, 0.8871)
    text = text_of(deviation(plain, gap=compared(reading(main, 0.83))))
    assert "**Result: above the range.**" in text
    assert "Only official reports count for this, and this is the report of a deviation." in text
    assert NOW not in text


def test_the_numbers_are_in_no_other_file(plain: CycleResult) -> None:
    """Only report.md has the shares, and rounded."""
    before = render(plain)
    main = Interval(0.7449, 0.7012, 0.7871)
    after = render(replace(plain, gap=compared(reading(main, 0.74))))
    assert before.keys() == after.keys()
    assert {name for name in before if before[name] != after[name]} == {"report.md"}
