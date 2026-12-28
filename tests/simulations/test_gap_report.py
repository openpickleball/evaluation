# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report of the study of a rating gap, under results of every kind.

A sentence that is false, or that says more than the numbers show, is a defect here.
"""

import csv
import io
import re
import statistics
from collections import Counter
from functools import cache

import pytest
from small_gap import Case, Made, but, made_up, small_gap
from test_weight_report import section, tables

from open_evaluation.rating_gap import Outcome
from open_evaluation.simulations.gap_leagues import CELLS
from open_evaluation.simulations.gap_report import (
    CELL_FILE,
    CSV_NAMES,
    FIGURE,
    LEAGUES,
    csv_files,
    markdown,
)
from open_evaluation.simulations.gap_study import GapResults, cell_rows

SECTIONS = [
    "The outcome",
    "What this study cannot say",
    "What was run",
    "Does the calculation find the true share",
    "Does the check work",
    "What the rule said",
    "For information: the intervals and simpler calculations",
    "How to run it",
    "Files",
]
TOP, LIMITS, RUN, FOUND, CHECK, RULE, INFORMATION, *_ = SECTIONS
NAMES = [f"`{cell.name}`" for cell in CELLS]
HOLDS = "**Both conditions hold.**"
NO_RULE = "`METHOD.md` gets no rule"


def off(case: Case, usual: Made) -> Made | None:
    """The calculation reads high in cell 5, and is not settled or not precise in 7 and 9."""
    if case.last and case.number == 5:
        return Made(0.034, check=0.034)
    if case.last and case.number == 7:
        return Made(0.03 if case.league < 100 else 0.0)
    if case.last and case.number == 9:
        return Made(0.03, width=0.13)
    if case.last and case.number == 15:
        return Made(0.05, check=0.05)
    return None


def unblocked(case: Case, usual: Made) -> Made | None:
    """The check lets courts by own estimates pass, and blocks one sound cell."""
    if case.number == 13 and case.last:
        return Made(0.2, check=0.2)
    if case.number == 2 and case.last:
        return Made(check=0.1)
    return None


@cache
def fine_text() -> str:
    return markdown(made_up())


@cache
def off_text() -> str:
    return markdown(made_up(but(off)))


@cache
def unblocked_text() -> str:
    return markdown(made_up(but(unblocked)))


def plain(text: str) -> str:
    return " ".join(text.split())


def test_the_sections_stand_in_the_order_of_the_plan() -> None:
    for text in (fine_text(), off_text(), unblocked_text()):
        assert re.findall(r"^## (.*)$", text, re.MULTILINE) == SECTIONS


# The outcome


def test_the_top_when_both_conditions_hold() -> None:
    top = section(fine_text(), TOP)
    assert HOLDS in top and NO_RULE not in top
    assert "is added to `METHOD.md` in the pull request that publishes this report" in top
    assert tables(top) == []


def test_the_top_when_the_calculation_misses() -> None:
    top = section(off_text(), TOP)
    assert HOLDS not in top and NO_RULE in top
    assert "**The calculation does not find the true share well enough.**" in top
    assert "**The check works.**" in top
    (rows,) = tables(top)
    assert [tuple(row.values()) for row in rows] == [
        (NAMES[4], "7,500", "+3.4 [+3.4, +3.4]", "does not recover"),
        (NAMES[6], "7,500", "+1.5 [0.0, +3.0]", "not settled"),
        (NAMES[8], "7,500", "+3.0 [+3.0, +3.0]", "not precise"),
    ]


def test_the_top_when_the_check_fails() -> None:
    top = section(unblocked_text(), TOP)
    assert HOLDS not in top and NO_RULE in top
    assert "**The calculation finds the true share.**" in top
    assert "**The check does not work well enough.**" in top
    (rows,) = tables(top)
    assert [tuple(row.values())[:3] for row in rows] == [
        (f"Verdicts in {NAMES[12]}", "7,500", "200 of 200"),
        ("Sound leagues blocked, cells 1 to 9 together", "7,500", "200 of 1,800"),
    ]


def test_the_top_when_no_league_is_ready() -> None:
    def few(case: Case, usual: Made) -> Made:
        return Made(players=399)

    text = markdown(made_up(but(few)))
    top = section(text, TOP)
    assert NO_RULE in top
    assert "no league in cells 1 to 9 was ready for a verdict at 7,500 usable matches" in top
    assert tables(top) == []
    assert "n/a" in section(text, CHECK)


def test_a_check_that_nothing_needed_is_not_said_to_fail() -> None:
    def few(case: Case, usual: Made) -> Made:
        return Made(players=399)

    top = section(markdown(made_up(but(few))), TOP)
    assert "**The study does not show that the check works.**" in top
    # No rate was too high, so nothing says that it does not work.
    assert "does not work" not in top


@pytest.mark.parametrize("made", [Made(width=0.13), Made(0.03, width=0.13)])
def test_a_cell_that_is_not_precise_is_not_said_to_miss(made: Made) -> None:
    def wide(case: Case, usual: Made) -> Made | None:
        return made if case.number == 4 else None

    top = section(markdown(made_up(but(wide))), TOP)
    assert "**The study does not show that the calculation finds the true share.**" in top
    assert "does not find" not in top
    assert NO_RULE in top


def test_the_top_when_both_fail() -> None:
    def both(case: Case, usual: Made) -> Made | None:
        return off(case, usual) or unblocked(case, usual)

    top = section(markdown(made_up(but(both))), TOP)
    assert "does not find the true share well enough" in top
    assert "The check does not work well enough" in top
    assert len(tables(top)) == 2 and top.count(NO_RULE) == 1


def width_of(numbers: tuple[int, ...], small: float, large: float) -> str:
    """The top of the report when some cells have these widths, and a check that is far off."""

    def change(case: Case, usual: Made) -> Made | None:
        if case.number not in numbers:
            return None
        return Made(width=large if case.last else small, check=0.2)

    return plain(section(markdown(made_up(but(change))), TOP))


def test_the_second_condition_says_all_that_it_needs() -> None:
    top = plain(section(fine_text(), TOP))
    for words in (
        "at least half of the leagues of cell 13",
        "at least one league of cells 1 to 9",
        "in each of cells 13 and 14",
        "none of cells 1 to 12",
        "not settled",
    ):
        assert words in top, words


def test_a_check_that_was_not_tried_on_own_estimates_is_said_so() -> None:
    top = width_of((13, 14), 0.2, 0.2)
    assert "**The study does not show that the check works.**" in top and NO_RULE in top
    assert "at 7,500 usable matches, 0 of 200 leagues of cell 13 were ready for a verdict" in top
    assert "blocks a sound league" not in top
    assert "**The calculation finds the true share.**" in top
    assert "of cell 13 were ready" not in width_of((14,), 0.2, 0.2)


def test_leagues_that_were_ready_only_at_the_smaller_size_tried_the_check_there() -> None:
    top = width_of(tuple(range(1, 10)), 0.1, 0.2)
    assert "| 2,500 | 1,800 of 1,800 |" in top
    assert "could not be tried" not in top
    assert "how often the check blocks a sound league at 7,500 usable matches" in top


# What the study can't say, and what was run


def test_the_limits() -> None:
    text = plain(section(fine_text(), LIMITS))
    for words in (
        "made up",
        "the engine's own model of points",
        "One format",
        "courts that we chose",
        "Only large misses are found",
        "about 63%",
        "about 86%",
        "about three times the least data",
        "cannot be corrected",
        "`v2` was not tested",
        "not separate confirmations",
        "not corrected",
    ):
        assert words in text, words


def test_the_exceptions_to_how_a_league_is_played_are_named() -> None:
    text = plain(section(fine_text(), RUN))
    assert "What all leagues have in common" not in text
    for words in (
        "the estimates in cells 15 and 16",
        "the log-odds of a point in cells 17 and 18",
        "the true levels after the start in cells 19 and 20",
        "at least 5 earlier matches",
    ):
        assert words in text, words


def test_what_was_run() -> None:
    text = plain(section(fine_text(), RUN))
    for words in (
        "openpickleball-engine 1.1.0",
        "Seed: 7.",
        "200 in each of 20 cells, so 4,000 leagues",
        "2,500 and 7,500 usable matches",
        "800 players",
        "mean 3.8 and SD 0.6",
        "60%",
        "2.00 to 8.00",
        "120 random players play 3 rounds on 30 courts",
        "400 players",
        "10 counted matches",
        "2,500 usable matches",
        "0.12",
        "69% to 79%",
        "0.08",
        "No large miss found",
        "fixed before the study was run",
    ):
        assert words in text, words
    (cells,) = tables(section(fine_text(), RUN))
    assert [row["Number"] for row in cells] == [str(at) for at in range(1, 21)]
    assert [row["Cell"] for row in cells] == NAMES
    shares = [row["True share"] for row in cells]
    assert shares[:3] == ["78.6%", "73.3%", "68.8%"]
    assert shares[16] == shares[17] == "72.3%"
    assert shares[18] == shares[19] == "73.3%"


# The tables


def test_the_errors_and_readings_of_every_cell() -> None:
    text = section(off_text(), FOUND)
    small, large = tables(text)
    for rows, last in ((small, False), (large, True)):
        assert [row["Cell"] for row in rows] == NAMES
        words = [row["Reading"] for row in rows]
        expected = ["recovers"] * 20
        expected[12] = expected[13] = "does not recover"
        if last:
            expected[4], expected[6], expected[8] = (
                "does not recover",
                "not settled",
                "not precise",
            )
            expected[14] = "does not recover"
        assert words == expected
        assert {row["Leagues with a result"] for row in rows} == {"200 of 200"}
    assert large[4]["Median error"] == "+3.4 [+3.4, +3.4]"
    assert large[0]["Median error"] == "0.0 [0.0, 0.0]"
    assert (large[4]["Narrow enough"], large[8]["Narrow enough"]) == ("100.0%", "0.0%")
    assert f"]({FIGURE})" in text


def test_the_cells_without_a_bar_that_miss_are_named() -> None:
    named = section(section(off_text(), FOUND), "The cells without a bar")
    assert NAMES[14] in named and NAMES[15] not in named
    assert "a shared habit" in named
    none = section(section(fine_text(), FOUND), "The cells without a bar")
    assert (
        "None of cells 10 to 12 and 15 to 20 is precise and does not recover the true share at "
        "7,500 usable matches." in none
    )
    assert "Of cells 10 to 12 and 15 to 20," in named
    for text in (named, none):
        assert 'cells 13 and 14 is in the section "Does the check work"' in text
    assert not any(name in none for name in NAMES)


def test_a_narrow_interval_is_only_one_need_of_a_verdict() -> None:
    def few(case: Case, usual: Made) -> Made:
        return Made(players=300)

    text = markdown(made_up(but(few)))
    assert tables(section(text, RULE))[0][0]["Not enough data"] == "100.0%"
    found = plain(section(text, FOUND))
    assert "so that the rule could give a verdict" not in found
    assert "A verdict also needs enough players and usable matches" in found


def test_the_figure_is_explained() -> None:
    text = plain(section(section(fine_text(), FOUND), "The figure"))
    assert "Where no league of a cell has a result, the figure says so" in text


def test_the_files_do_not_promise_what_they_lack() -> None:
    text = plain(section(fine_text(), "Files"))
    assert "every number of the tables" not in text
    assert "The 95% intervals of the rates" in text and "are not in it" in text


def test_the_rates_of_the_check() -> None:
    own, sound, alone = tables(section(unblocked_text(), CHECK))
    assert [(row["Cell"], row["Usable matches"]) for row in own] == [
        (name, size) for name in NAMES[12:14] for size in ("2,500", "7,500")
    ]
    assert [row["Ready without the check"] for row in own] == ["200 of 200"] * 4
    assert [row["Verdicts"].split(" ")[0] for row in own] == ["0.0%", "100.0%", "0.0%", "0.0%"]
    assert [row["Verdicts"].endswith("fails") for row in own] == [False, True, False, False]
    assert [row["Blocked"].split(" ")[0] for row in sound] == ["0.0%", "11.1%"]
    assert [row["Ready without the check"] for row in sound] == ["1,800 of 1,800"] * 2
    assert sound[1]["Blocked"].endswith("fails")
    assert [row["Cell"] for row in alone] == NAMES[:9]
    assert alone[1]["7,500"].startswith("100.0%") and alone[1]["2,500"].startswith("0.0%")


def test_every_outcome_of_the_rule_is_a_rate() -> None:
    results = made_up(but(unblocked))
    rows = tables(section(unblocked_text(), RULE))
    assert len(rows) == 2
    for size, table in zip((2500, 7500), rows, strict=True):
        assert [row["Cell"] for row in table] == NAMES
        for cell, row in zip(CELLS, table, strict=True):
            looks = [o for o in results.looks if (o.cell, o.size) == (cell.name, size)]
            counted = Counter(look.reading.outcome for look in looks)
            assert [row[outcome.capitalize()] for outcome in Outcome] == [
                f"{counted[outcome] / 200:.1%}" for outcome in Outcome
            ]


def test_the_other_calculations() -> None:
    small, large = tables(section(off_text(), INFORMATION))
    assert [row["Cell"] for row in large] == NAMES
    row = large[4]
    assert row["Median width"] == "0.100"
    assert row["Holds the true share"].startswith("100.0% [")
    assert row["Every match the same"] == "+6.4"
    assert row["Estimates against scores"] == "-10.0"
    assert row["Check"] == "+3.4"
    assert small[12]["Holds the true share"].startswith("0.0% [")


def test_a_tiny_run_has_a_whole_report() -> None:
    text = markdown(small_gap())
    assert re.findall(r"^## (.*)$", text, re.MULTILINE) == SECTIONS
    assert "None" not in text.replace("None of cells", "") and "nan" not in text
    # Two leagues have no interval of a median.
    assert "[n/a]" in text
    assert "20 and 60 usable matches" in text


def test_leagues_without_a_result_leave_no_empty_number() -> None:
    def none(case: Case, usual: Made) -> Made | None:
        return Made(None, check=None) if case.number == 1 else None

    results = made_up(but(none))
    text = markdown(results)
    (row, *_) = tables(section(text, FOUND))[0]
    assert row["Leagues with a result"] == "0 of 200"
    assert (row["Median error"], row["Reading"]) == ("n/a", "not precise")
    assert "None" not in text.replace("None of cells", "")
    assert all("None" not in one for one in csv_files(results).values())


def test_the_text_keeps_to_plain_characters() -> None:
    for text in (fine_text(), off_text(), unblocked_text()):
        assert text.isascii()


# The files


def rows_of(results: GapResults, name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(csv_files(results)[name])))


def test_the_table_of_the_leagues_gives_every_other_number_again() -> None:
    results = made_up(but(off), leagues=40)
    leagues, cells = rows_of(results, LEAGUES), rows_of(results, CELL_FILE)
    assert (len(leagues), len(cells)) == (20 * 40 * 2, 20 * 2)
    for cell in cells:
        own = [
            row
            for row in leagues
            if (row["cell"], row["usable_matches"]) == (cell["cell"], cell["usable_matches"])
        ]
        truth = float(cell["true_share"])

        def error(name: str, own: list = own, truth: float = truth) -> float:
            return statistics.median(float(row[name]) for row in own) - truth

        assert float(cell["error"]) == pytest.approx(error("share"), abs=2e-6)
        assert float(cell["direct_error"]) == pytest.approx(error("direct"), abs=2e-6)
        assert float(cell["by_match_error"]) == pytest.approx(error("by_match"), abs=2e-6)
        assert float(cell["check_error"]) == pytest.approx(error("check"), abs=2e-6)
        widths = [float(row["high_95"]) - float(row["low_95"]) for row in own]
        assert float(cell["width"]) == pytest.approx(statistics.median(widths), abs=2e-6)
        outcomes = Counter(row["outcome"] for row in own)
        for outcome in Outcome:
            assert int(cell[outcome.replace(" ", "_")]) == outcomes[outcome]
        covered = sum(float(row["low_95"]) <= truth <= float(row["high_95"]) for row in own)
        assert int(cell["covered"]) == covered
    assert [cell["reading"] for cell in cells] == [str(r.recovery) for r in cell_rows(results)]


def test_the_row_of_a_league() -> None:
    results = small_gap()
    rows = rows_of(results, LEAGUES)
    assert len(rows) == len(results.looks)
    for row, look in zip(rows, results.looks, strict=True):
        reading = look.reading
        assert (row["cell"], int(row["league"])) == (look.cell, look.league)
        assert int(row["players"]) == reading.players
        assert row["outcome"] == reading.outcome == "not enough data"
        for text, value in (
            (row["share"], reading.main and reading.main.estimate),
            (row["low_95"], reading.main and reading.main.low),
            (row["high_95"], reading.main and reading.main.high),
            (row["check"], reading.check),
            (row["direct"], look.direct),
            (row["by_match"], look.by_match),
        ):
            assert text == ("" if value is None else f"{value:.9f}")


def test_the_files_are_those_that_the_report_names() -> None:
    assert tuple(csv_files(small_gap())) == CSV_NAMES == ("cells.csv", "leagues.csv")
    assert all(f"`{name}`" in section(fine_text(), "Files") for name in CSV_NAMES)
