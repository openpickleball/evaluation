# SPDX-License-Identifier: AGPL-3.0-or-later
import csv
import io
import re
from collections import Counter
from pathlib import Path

import pytest
from small_study import (
    BETTER,
    OPEN,
    SMALL_DIFFERENCE,
    WORSE,
    made_up,
    small_study,
)

from open_evaluation.intervals import Interval
from open_evaluation.simulations.self_reported import (
    PARTS,
    PRESENT,
    SelfReportedResults,
)
from open_evaluation.simulations.study import Verdict
from open_evaluation.simulations.study_report import CSV_NAMES, csv_files, markdown
from open_evaluation.terms import HASH_LIST, check_text, load_hashes

HASHES = load_hashes(Path(__file__).parents[2] / HASH_LIST)


def section(text: str, heading: str) -> str:
    """The text under a heading, down to the next one of any level."""
    found = re.search(
        rf"^#+ {re.escape(heading)}\n(.*?)(?=^#|\Z)", text, flags=re.MULTILINE | re.DOTALL
    )
    assert found, heading
    return found[1]


def rows_of(text: str) -> list[list[str]]:
    """The rows of the first table in a text, with its header."""
    lines = [line for line in text.splitlines() if line.startswith("|")]
    rows = [[cell.strip() for cell in line.strip("|").split(" | ")] for line in lines]
    return [row for row in rows if set("".join(row)) != {"-"}]


def rows_in(name: str, results: SelfReportedResults) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(csv_files(results)[name])))


def always(interval: Interval) -> SelfReportedResults:
    return made_up(lambda world, setting, second: interval)


def test_the_report_opens_with_what_it_cannot_say_then_the_run_then_the_summary() -> None:
    headings = re.findall(r"^## (.*)$", markdown(small_study()), flags=re.MULTILINE)
    assert headings[:3] == ["What this study cannot say", "What was run", "Summary"]
    limits = section(markdown(small_study()), "What this study cannot say")
    for said in ("how noisy", "0.6", "present settings only", "section 9", '"no move"'):
        assert said in limits


def test_the_run_is_told_with_its_numbers() -> None:
    told = section(markdown(always(OPEN)), "What was run")
    for said in (
        "openpickleball-engine 1.1.0",
        "Seed: 7.",
        "Leagues in each world: 250.",
        "Leagues 0 to 49 are the tuning leagues",
        "Leagues 50 to 249 are the test leagues",
        "Part 1: the weight: settings with the present one: 13; worlds: 14.",
        "Part 2: the repeat limit: settings with the present one: 14; worlds: 20.",
        "Comparisons with the present setting: 2,544.",
    ):
        assert said in told


@pytest.mark.parametrize("interval", [BETTER, WORSE, SMALL_DIFFERENCE, OPEN])
def test_the_summary_counts_each_verdict_in_its_own_column(interval: Interval) -> None:
    text = markdown(always(interval))
    column = {BETTER: 0, WORSE: 1, SMALL_DIFFERENCE: 2, OPEN: 3}[interval]
    header, *counts = rows_of(section(text, "Summary"))
    assert header == ["Measure", *Verdict]
    expected = ["0"] * 4
    expected[column] = "1272"
    assert counts == [["main", *expected], ["second", *expected]]
    header, *worlds = rows_of(section(text, "Part 2: the repeat limit, `v1`"))
    assert header[2:6] == list(Verdict)
    assert len(worlds) == 36
    expected[column] = "13"
    assert all(row[2:6] == expected for row in worlds)


def test_the_three_kinds_of_world_read_differently() -> None:
    def interval(world: str, setting: str, second: bool) -> Interval:
        if world.startswith("noise") and setting in ("weight 0.10", "weight 0.20"):
            return BETTER
        if world.startswith("wrong") and setting == "limit off":
            return OPEN
        return WORSE if setting == "weight 1.00" else SMALL_DIFFERENCE

    better, open_, settled = (
        section(markdown(made_up(interval)), "Part 1: the weight, `v1`").strip().splitlines()[-3:]
    )
    assert "At least one setting was better than the present one:** 6 of 14 worlds." in better
    assert "noise x2: fixed skill (weight 0.10; weight 0.20)." in better
    assert "at least one was not settled:** 2 of 14 worlds." in open_
    assert "not ruled out" in open_
    assert "wrong scores: fixed skill (1 of 12 not settled)" in open_
    assert "every one was settled:** 6 of 14 worlds." in settled
    assert "as league: changing skill" in settled


def test_small_and_unknown_differences_are_never_called_no_difference() -> None:
    for results in (*(always(x) for x in (BETTER, WORSE, SMALL_DIFFERENCE, OPEN)), small_study()):
        text = markdown(results).lower()
        assert "no difference" not in text
        assert "the same accuracy" not in text
        assert "no effect" not in text


def test_the_number_of_settings_stands_beside_every_best_one() -> None:
    # Its difference is that of the main measure.
    results = made_up(lambda _, __, second: WORSE if second else OPEN, best="limit off")
    text = markdown(results)
    assert text.count("limit off (best of 13)") == 14 * 2
    assert text.count("limit off (best of 14)") == 36 * 2
    assert "+0.00400 [-0.00100, +0.00900] | not settled |" in text


def test_the_present_setting_can_be_the_best_one() -> None:
    text = markdown(made_up(lambda *_: WORSE, best=PRESENT))
    assert text.count("present (best of 13) | none, it is the present one | none |") == 28


def test_the_places_where_the_measures_disagree_are_named() -> None:
    def interval(world: str, setting: str, second: bool) -> Interval:
        return OPEN if second and setting == "at most 2" else SMALL_DIFFERENCE

    text = markdown(made_up(interval))
    _, *rows = rows_of(section(text, "Where the two measures disagree"))
    assert len(rows) == 36 * 2
    assert {row[-1] for row in rows} == {"at most 2 (no material difference, then not settled)"}
    assert "| 1 of 13 |" in text
    agreed = markdown(always(OPEN))
    assert "Nowhere" in section(agreed, "Where the two measures disagree")


def test_the_controls_stand_beside_their_weights() -> None:
    def interval(world: str, setting: str, second: bool) -> Interval:
        winners = {
            "as league": ("weight 0.20", "all weights as at 0.20"),
            "noise x2": ("weight 0.20",),
            "noise x3": ("all weights as at 0.20",),
        }
        return BETTER if setting in winners.get(world.split(":")[0], ()) else OPEN

    text = section(markdown(made_up(interval)), "Controls, `v1`")
    weights = rows_of(text.split("In how many")[1])
    assert weights == [
        [
            "Weight",
            "Both better",
            "Only the weight better",
            "Only the control better",
            "Neither better",
        ],
        ["0.20", "2", "2", "2", "8"],
        ["0.60", "0", "0", "0", "14"],
        ["0.90", "0", "0", "0", "14"],
    ]
    rows = {row[0]: row for row in rows_of(text.split("In how many")[0])}
    assert rows["noise x2: fixed skill"][1:3] == ["+0.00300 better", "+0.00400 not settled"]


def test_a_value_that_rounds_to_zero_has_no_sign() -> None:
    tiny = Interval(-1e-9, -1e-8, 1e-8)
    results = always(tiny)
    assert "-0.00000" not in markdown(results)
    assert "-0.000000" not in csv_files(results)["comparisons.csv"]
    assert "0.00000 no material difference" in markdown(results)


def test_a_calibration_at_an_end_of_the_grid_is_told() -> None:
    results = made_up(lambda *_: OPEN, at_bound=True)
    total = 14 * 2 * 13 + 20 * 2 * 14
    assert f"where a better value may lie beyond it: {total} of {total}." in markdown(results)
    assert {row["at_an_end_of_the_grid"] for row in rows_in("calibrations.csv", results)} == {"yes"}


def test_a_world_without_both_kinds_of_entries_has_no_noise() -> None:
    results = made_up(lambda *_: OPEN, look=(0.0, 0.0, 0.1, 5.0))
    assert "| as league: fixed skill | n/a |" in markdown(results)
    assert {
        row["self_reported_noise_divided_by_league_noise"] for row in rows_in("noise.csv", results)
    } == {""}


def test_every_setting_of_the_report_is_explained() -> None:
    _, *rows = rows_of(section(markdown(small_study()), "The settings"))
    settings = {row[0]: row[1:] for row in rows}
    assert settings.keys() == {setting.name for part in PARTS for setting in part.settings}
    assert settings["present"] == ["0.400", "0.750", "0.900", "1.000", "0.5", "4", "90"]
    assert settings["limit off, weight 0.60"] == [
        *("0.600", "0.750", "0.900", "1.000"),
        *("1", "none", "90"),
    ]
    assert settings["all weights as at 0.90"][:4] == ["0.686", "1.286", "1.543", "1.714"]


def test_every_world_is_explained() -> None:
    text = markdown(always(OPEN))
    for part in PARTS:
        for world in part.worlds:
            first, _, second = world.name.partition(": ")
            assert f"`{first}`" in text
            assert f"`{second}`" in text or second.replace("skill", "").strip() in text


def test_the_comparisons_are_in_a_file_with_every_number() -> None:
    results = small_study()
    rows = rows_in("comparisons.csv", results)
    assert len(rows) == results.study.compared == len(results.study.contrasts)
    for row, contrast in zip(rows, results.study.contrasts, strict=True):
        assert row["verdict"] == contrast.verdict
        assert float(row["difference"]) == pytest.approx(contrast.interval.estimate, abs=1e-6)
        assert float(row["low_corrected"]) == pytest.approx(contrast.corrected.low, abs=1e-6)
        assert row["measure"] == ("second" if contrast.second else "main")


def test_a_score_file_holds_the_difference_from_the_present_setting() -> None:
    results = small_study()
    rows = rows_in("scores.csv", results)
    assert len(rows) == len(results.study.scores)
    present = {}
    for row in rows:
        key = (row["part"], row["world"], row["base"], row["scored_on"])
        if row["setting"] == PRESENT:
            present[key] = row
        for name in ("brier_own_a", "log_loss_present_a", "brier_early"):
            expected = float(present[key][name]) - float(row[name])
            assert float(row[f"{name}_difference"]) == pytest.approx(expected, abs=2e-6)
    differences = {
        (r["world"], r["base"], r["scored_on"], r["setting"]): r["difference"]
        for r in rows_in("comparisons.csv", results)
        if r["measure"] == "main"
    }
    for row in rows:
        key = (row["world"], row["base"], row["scored_on"], row["setting"])
        if key in differences:
            found = float(row["brier_own_a_difference"])
            assert found == pytest.approx(float(differences[key]), abs=2e-6)


def test_the_other_files_have_a_row_for_everything() -> None:
    results = small_study()
    assert tuple(csv_files(results)) == CSV_NAMES
    # 2 worlds of 13 settings and 2 of 14, under 2 bases.
    assert len(rows_in("calibrations.csv", results)) == (2 * 13 + 2 * 14) * 2
    assert len(rows_in("rating-error.csv", results)) == (2 * 13 + 2 * 14) * 2
    # The two worlds of the second part have 2 places and 1.
    assert len(rows_in("best-settings.csv", results)) == (2 + 3) * 2
    assert len(rows_in("noise.csv", results)) == 4
    assert len(rows_in("fabricated-gain.csv", results)) == 23 * 2 * 2
    groups = Counter(row["group_error"] != "" for row in rows_in("rating-error.csv", results))
    assert groups == {True: 28, False: 80}


def test_every_file_and_figure_that_the_report_names_exists() -> None:
    text = markdown(small_study())
    assert set(re.findall(r"`([\w-]+\.csv)`", text)) == set(CSV_NAMES)


def test_every_table_has_as_many_cells_in_each_row() -> None:
    for results in (small_study(), always(OPEN)):
        for block in markdown(results).split("\n\n"):
            if block.startswith("|"):
                assert len({line.count("|") for line in block.splitlines()}) == 1


def test_every_sentence_passes_the_wording_check() -> None:
    def mixed(world: str, setting: str, second: bool) -> Interval:
        kinds = (BETTER, WORSE, SMALL_DIFFERENCE, OPEN)
        return kinds[(len(world) + len(setting) + second) % 4]

    for results in (
        *(always(x) for x in (WORSE, OPEN)),
        made_up(mixed, best="limit off", at_bound=True, look=(0.0, 0.0, 0.0, 0.0)),
    ):
        check_text(markdown(results), "report", HASHES)
