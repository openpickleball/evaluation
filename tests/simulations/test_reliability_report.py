# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report of the study of reliability, under results of every kind.

A sentence that is false, or that says more than the intervals show, is a defect here.
"""

import csv
import io
import re

import pytest
from small_reliability import (
    ABOVE,
    BELOW,
    FEW,
    NAMES,
    OPEN,
    WITHIN,
    made_up,
    small_reliability,
)

from open_evaluation.simulations.labels import CANDIDATES, PRESENT
from open_evaluation.simulations.reliability_report import (
    CSV_NAMES,
    GAINS,
    REPORT_NAME,
    STATED_ERRORS,
    STEPS,
    csv_files,
    markdown,
)
from open_evaluation.simulations.reliability_study import (
    FALL,
    GAIN,
    OVERALL,
    REGULARS,
    SPECIAL,
    STATED,
    Finding,
    GainRow,
    ReliabilityResults,
)

SECTIONS = [
    "What this study cannot say",
    "What was run",
    "Does the error fall as the label rises?",
    "Does a stated error hold in another world?",
    "Does another input tell more?",
    "The candidates",
    "For information",
    "How to run it",
    "Files",
]


def section(text: str, heading: str) -> str:
    """The text under a heading, up to the next one of its level or above."""
    level, start = next(
        (len(found[1]), found.end())
        for found in re.finditer(r"^(#+) (.*)$", text, re.MULTILINE)
        if found[2] == heading
    )
    rest = text[start:]
    end = re.search(rf"^#{{1,{level}}} ", rest, re.MULTILINE)
    return rest[: end.start()] if end else rest


def rows_of(text: str, first: str) -> list[list[str]]:
    """The cells of every row of the table whose header starts with this cell."""
    lines = iter(text.splitlines())
    for line in lines:
        if line.startswith(f"| {first} |"):
            next(lines)
            found = []
            for row in lines:
                if not row.startswith("|"):
                    return found
                found.append([cell.strip() for cell in row.strip("|").split(" | ")])
            return found
    raise AssertionError(f"no table that starts with {first}")


def in_section(results: ReliabilityResults, heading: str) -> str:
    return section(markdown(results), heading)


KINDS = {
    "above": lambda row: ABOVE,
    "below": lambda row: BELOW,
    "within": lambda row: WITHIN,
    "open": lambda row: OPEN,
    "few": lambda row: FEW,
}


def test_the_sections_stand_in_the_order_of_the_plan() -> None:
    assert re.findall(r"^## (.*)$", markdown(made_up()), re.MULTILINE) == SECTIONS


def test_the_limits_come_first_and_name_what_was_not_studied() -> None:
    text = in_section(made_up(), SECTIONS[0])
    for words in (
        "no number here is a promise to a player",
        "11 scenarios",
        "0.8",
        "how fast reliability should fade",
        "openpickleball/engine#86",
        "only `v1`",
        "no ship verdict",
        "text for players",
    ):
        assert words.lower() in text.lower(), words


def test_what_was_run_comes_from_the_results() -> None:
    text = in_section(made_up(), SECTIONS[1])
    for words in (
        "Seed: 7.",
        "Leagues in each world: 500.",
        "Leagues 0 to 99",
        "Leagues 100 to 499",
        "2,113",
        "openpickleball-engine 1.1.0",
        "f9149f3c38a01efc",
    ):
        assert words in text, words
    assert "leagues 0 to 0 " in markdown(small_reliability()).lower()


@pytest.mark.parametrize("which", range(5))
def test_every_verdict_is_counted_under_its_own_name(which: int) -> None:
    choose = list(KINDS.values())[which]
    results = made_up(step=choose, stated=choose, gain=choose)

    def counts(total: int) -> list[str]:
        return [str(total if at == which else 0) for at in range(5)]

    text = in_section(results, SECTIONS[2])
    # 16 cells of regulars and 10 of special players, with 6 comparisons each.
    rows = {tuple(row[:2]): row[2:] for row in rows_of(text, "Worlds")}
    assert rows == {
        ("11 scenarios", REGULARS): counts(66),
        ("11 scenarios", SPECIAL): counts(54),
        ("5 other assumptions", REGULARS): counts(30),
        ("5 other assumptions", SPECIAL): counts(6),
        ("all", "all"): counts(156),
    }
    text = in_section(results, SECTIONS[3])
    rows = {tuple(row[:3]): row[3:] for row in rows_of(text, "Mapping")}
    for mapping in ("steady", "pooled"):
        assert rows[mapping, "11 scenarios", SPECIAL] == counts(63)
        assert rows[mapping, "all", "all"] == counts(182)
    text = in_section(results, SECTIONS[4])
    rows = {tuple(row[:3]): row[3:] for row in rows_of(text, "Compared with")}
    assert rows["the present label", "all", "all"] == counts(26 * 21)
    assert rows["`RD alone`", "all", "all"] == counts(26 * 19)
    assert rows["`matches`", "all scenarios together", "all players"] == counts(19)


def test_the_columns_of_the_counts_are_the_verdicts() -> None:
    text = markdown(made_up())
    for first, words in (("Worlds", FALL), ("Mapping", STATED), ("Compared with", GAIN)):
        (header,) = (x for x in text.splitlines() if x.startswith(f"| {first} | "))
        assert header.endswith(" | ".join(words.every) + " |")


@pytest.mark.parametrize("choose", KINDS.values(), ids=KINDS)
@pytest.mark.parametrize("value", [None, 0.0, 1.0])
def test_no_result_leaves_a_hole_or_an_odd_character(choose, value: float | None) -> None:
    text = markdown(
        made_up(step=choose, stated=choose, gain=choose, value=value, median=lambda row: None)
    )
    assert not re.search(r"\b(None|nan|inf)\b", text)
    assert text.isascii()
    assert "not reached" in text
    for line in text.splitlines():
        assert line.count("**") % 2 == 0
    # Every row of a table has as many cells as its header.
    for block in re.findall(r"(?:^\|.*\n)+", text, re.MULTILINE):
        assert len({line.count("|") for line in block.splitlines()}) == 1


def test_a_comparison_with_too_few_leagues_shows_no_difference() -> None:
    text = in_section(made_up(step=lambda row: FEW), SECTIONS[2])
    rows = rows_of(text, "World")
    assert len(rows) == 26
    assert all(cell == "too few leagues" for row in rows for cell in row[2:])
    row = rows_of(in_section(made_up(step=lambda row: ABOVE), SECTIONS[2]), "World")[0]
    assert row == ["steady", "regulars", *["+0.300 falls"] * 6]


def test_the_two_mappings_have_their_own_tables() -> None:
    def stated(row) -> Finding:
        return ABOVE if row.mapping == "steady" else WITHIN

    text = in_section(made_up(stated=stated), SECTIONS[3])
    for mapping, cell in (
        ("steady", "+0.300 stated error too small"),
        ("pooled", "0.000 holds"),
    ):
        rows = rows_of(section(text, f"The {mapping} mapping"), "World")
        assert len(rows) == 26
        assert {found for row in rows for found in row[2:]} == {cell}


# The candidates


def candidates(results: ReliabilityResults) -> dict[str, list[str]]:
    return {row[0]: row for row in rows_of(in_section(results, "The candidates"), "Candidate")}


def test_a_candidate_has_one_row_with_what_it_was_picked_from() -> None:
    picks = {"connectivity cap": "connectivity cap, 40"}
    found = candidates(made_up(picks=picks))
    assert list(found) == [
        "connectivity cap, 40 (picked from 3)",
        "partner concentration, 0.25 (picked from 3)",
        "self-reported share, 0.25 (picked from 3)",
        "faster inactivity, 0.02 (picked from 3)",
        "leaning misses, 0.25 (picked from 3)",
        "change-point flag, 55 (picked from 3)",
        "all together",
    ]


def test_a_candidate_adds_something_only_when_it_beats_all_three() -> None:
    label = "connectivity cap, 40"
    cell = ("closed group", SPECIAL)

    def gain(but: str | None):
        def choose(row: GainRow) -> Finding:
            own = (row.world, row.kind) == cell and row.label == label
            return ABOVE if own and row.against != but else WITHIN

        return choose

    picks = {"connectivity cap": label}
    name = f"{label} (picked from 3)"
    row = candidates(made_up(gain=gain(None), picks=picks))[name]
    assert row[1] == "1 of 26: closed group (special players)"
    # In 1 cell better and in 25 no material difference from the present label.
    assert row[2:7] == ["1", "0", "25", "0", "0"]
    for but in (PRESENT, "RD alone", "matches"):
        assert candidates(made_up(gain=gain(but), picks=picks))[name][1] == "0 of 26"
    # Another strength of the same candidate that is better does not count.
    row = candidates(made_up(gain=gain(None)))["connectivity cap, 55 (picked from 3)"]
    assert row[1:7] == ["0 of 26", "0", "0", "26", "0", "0"]


def test_the_named_cells_of_a_candidate_are_the_right_ones() -> None:
    wanted = {
        (OVERALL, "all players"): ABOVE,
        ("steady", REGULARS): BELOW,
        ("improvers", REGULARS): OPEN,
        ("improvers", SPECIAL): FEW,
    }

    def gain(row: GainRow) -> Finding:
        # Against the references everything is worse, which must not be shown here.
        return wanted.get((row.world, row.kind), WITHIN) if row.against == PRESENT else BELOW

    def median(row) -> float | None:
        if (row.world, row.target) != ("steady", "established"):
            return 99
        return {PRESENT: 9, "leaning misses, 0.25": 12.5}.get(row.label)

    found = candidates(made_up(gain=gain, median=median))
    row = found["leaning misses, 0.25 (picked from 3)"]
    assert row[7:] == ["better", "worse", "not settled", "too few leagues", "12.5", "9"]
    assert found["all together"][-2:] == ["not reached", "9"]
    assert sum(int(cell) for cell in row[2:7]) == 26


def test_only_the_candidates_table_names_a_gain() -> None:
    text = markdown(made_up(gain=lambda row: ABOVE))
    counted = section(text, SECTIONS[4]).split("### How often")[1]
    assert not any(name in counted for name in CANDIDATES)
    assert "better" not in section(text, "For information")


def test_the_connectivity_cap_is_shown_in_both_closed_groups() -> None:
    def gain(row: GainRow) -> Finding:
        return ABOVE if (row.world, row.kind) == ("closed group", SPECIAL) else OPEN

    text = in_section(made_up(gain=gain), "The candidates")
    assert "offset that we chose" in text
    rows = rows_of(text, "World")
    assert [row[:2] for row in rows] == [
        ["closed group", SPECIAL],
        ["closed group", REGULARS],
        ["closed group, same level", SPECIAL],
        ["closed group, same level", REGULARS],
    ]
    assert rows[0][2:] == ["+0.30000", "[+0.20000, +0.40000]", "better"]
    assert rows[3][2:] == ["+0.30000", "[-0.10000, +0.70000]", "not settled"]


# The information


def test_the_information_says_that_it_has_no_verdict() -> None:
    text = in_section(made_up(), "For information")
    assert "have no verdict" in text
    assert "was not simulated" in section(text, "Moving one's own label")


def test_every_label_that_was_moved_has_its_plain_interval() -> None:
    rows = rows_of(section(markdown(made_up()), "Moving one's own label"), "Label")
    assert [row[0] for row in rows] == NAMES
    assert rows[0][1:] == ["-2.0 [-3.0, -1.0]"] * 5


def test_the_report_says_which_labels_the_engine_has() -> None:
    rows = {row[0]: row for row in rows_of(in_section(made_up(), SECTIONS[4]), "Label")}
    assert rows["connectivity cap"][-1].startswith("yes")
    for name in list(CANDIDATES)[1:]:
        assert rows[name][-1].startswith("no")


# The files


def table_of(results: ReliabilityResults, name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(csv_files(results)[name])))


def test_the_files_hold_every_comparison_and_are_all_listed() -> None:
    results = made_up()
    texts = csv_files(results)
    assert tuple(texts) == CSV_NAMES
    assert sum(len(table_of(results, name)) for name in (STEPS, STATED_ERRORS, GAINS)) == 2113
    listed = re.findall(r"^- `([^`]+)`", in_section(results, "Files"), re.MULTILINE)
    assert listed == list(CSV_NAMES)
    assert REPORT_NAME == "reliability.md"
    for text in texts.values():
        lines = list(csv.reader(io.StringIO(text)))
        assert len(lines) > 1
        assert len({len(line) for line in lines}) == 1


def test_a_comparison_in_a_file_has_both_intervals_or_none() -> None:
    row = table_of(made_up(gain=lambda row: ABOVE), GAINS)[0]
    assert row == {
        "world": "steady",
        "players": "regulars",
        "label": "connectivity cap, 55",
        "compared_with": "present",
        "leagues": "400",
        "difference": "0.300000",
        "low_95": "0.250000",
        "high_95": "0.350000",
        "low_corrected": "0.200000",
        "high_corrected": "0.400000",
        "verdict": "better",
    }
    row = table_of(made_up(gain=lambda row: FEW), GAINS)[0]
    assert list(row.values())[4:] == ["49", "", "", "", "", "", "too few leagues"]


def test_a_small_run_gives_a_whole_report() -> None:
    results = small_reliability()
    text = markdown(results)
    assert not re.search(r"\b(None|nan|inf)\b", text)
    assert "4 scenarios" in text and "11 scenarios" not in text
    assert set(csv_files(results)) == set(CSV_NAMES)
