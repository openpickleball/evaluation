# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a report says of singles and of rally matches."""

import csv
import io
import re
from dataclasses import replace

import pytest

from few_matches import Publisher, few_cycle
from group_data import grouped, with_groups
from open_evaluation.cycle_result import CycleResult
from open_evaluation.eligibility import OTHER_GROUPS, RALLY_DOUBLES, SIDE_OUT_SINGLES
from open_evaluation.group_results import FAVOURITES_WITHHELD
from open_evaluation.report_csv import csv_files
from report_data import result_of
from score_repo import ScorePlace, copy_scoring
from segment_data import Played
from test_cycle_report import headings, part, report
from test_group_results import MIXED

TITLE = "Singles and rally matches"


@pytest.fixture(scope="module")
def result() -> CycleResult:
    """Side-out singles have numbers, rally doubles are one match short, and no rally singles."""
    return result_of(grouped({SIDE_OUT_SINGLES: MIXED[:120], RALLY_DOUBLES: MIXED[:99]}))


def rows(result: CycleResult) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(csv_files(result)["groups.csv"]), strict=True))


def test_the_report_counts_the_four_groups(result: CycleResult) -> None:
    text = part(report(result), TITLE)
    for line in (
        "| Group | Matches in the window | Eligible | Scored |",
        "| Side-out doubles | 40 | 40 | 40 |",
        "| Side-out singles | 120 | 120 | 120 |",
        "| Rally doubles | 99 | 99 | 99 |",
        "| Rally singles | 0 | 0 | 0 |",
    ):
        assert f"\n{line}\n" in text
    assert "decide nothing" in text
    assert "No number here is over two groups" in text


def test_only_a_group_with_100_matches_has_a_part_with_numbers(result: CycleResult) -> None:
    text = part(report(result), TITLE)
    assert headings(text, 3) == ["Side-out singles"]
    own = text.split("### Side-out singles")[1]
    table, chance = result.groups[0].table, result.groups[0].favourite_chance
    accuracy = table.rows[0].metrics["accuracy"].value
    assert f"mean chance of {100 * chance:.1f}%" in own
    assert f"won {100 * accuracy:.1f}% of" in own
    for row in table.rows:
        assert own.count(f"\n| {row.name} |") >= 4
    assert f"{table.rows[0].metrics['brier'].value:.4f} [" in own
    assert "a = 0.476" in own


def test_the_report_names_the_groups_that_are_untested(result: CycleResult) -> None:
    text = report(result)
    says = "This cycle has no result for rally doubles or rally singles"
    until = "untested until a cycle has scored at least 100 real matches of it"
    for title in (TITLE, "Limitations"):
        assert says in part(text, title) and until in part(text, title)
    full = result_of(grouped(dict.fromkeys(OTHER_GROUPS, MIXED[:100])))
    assert "This cycle has no result for" not in report(full)
    none = result_of(grouped({}))
    assert "no result for side-out singles, rally doubles or rally singles" in report(none)


def test_the_limitations_say_what_the_settings_were_never_fitted_on(result: CycleResult) -> None:
    assert "never fitted on singles or on rally matches" in part(report(result), "Limitations")
    release = replace(result.release, parameter_set="v9")
    other = part(report(replace(result, release=release)), "Limitations")
    assert "never fitted on singles" not in other


def test_numbers_that_give_way_are_said_to(result: CycleResult) -> None:
    few = [replace(one, default=None) if n < 5 else one for n, one in enumerate(MIXED[:120])]
    near = [Played(chance=0.7, default=0.4 if n < 5 else 0.6) for n in range(120)]
    found = result_of(grouped({SIDE_OUT_SINGLES: few, RALLY_DOUBLES: near}))
    singles, doubles = part(report(found), TITLE).split("\n### ")[1:]
    assert "Counts only: 115 scored matches predicted and 5 declined." in singles
    assert "| Engine defaults | withheld | withheld | withheld | withheld |" in singles
    assert "defaults predicted 115 of them and have counts only" in singles
    assert "\nMatches: 120. The locked" in doubles
    assert FAVOURITES_WITHHELD in doubles
    assert doubles.count("| Engine defaults | withheld |") == 1
    [accuracy] = [
        one
        for one in rows(found)
        if (one["group"], one["row"], one["measure"], one["kind"])
        == ("rally doubles", "Engine defaults", "accuracy", "score")
    ]
    assert (accuracy["matches"], accuracy["value"], accuracy["hidden"]) == ("120", "", "withheld")


def test_the_report_says_that_the_defaults_took_matches_out() -> None:
    fewer = [replace(one, default=None) if n < 20 else one for n, one in enumerate(MIXED[:120])]
    text = part(report(result_of(grouped({SIDE_OUT_SINGLES: fewer}))), TITLE)
    assert "Matches: 100 of the 120 scored ones, because the engine's defaults declined" in text


def test_the_file_has_every_number_and_count(result: CycleResult) -> None:
    found = rows(result)
    counts = {
        (one["group"], one["measure"]): one["matches"] for one in found if one["kind"] == "count"
    }
    assert counts["side-out doubles", "scored"] == "40"
    assert counts["rally doubles", "in_window"] == counts["rally doubles", "eligible"] == "99"
    assert counts["rally singles", "history_eligible"] == "0"
    assert len(counts) == 16
    assert {one["group"] for one in found if one["kind"] != "count"} == {"side-out singles"}
    table = result.groups[0].table
    numbers = {(one["row"], one["kind"], one["measure"]): one for one in found}
    for row in table.rows:
        for kind, estimates in (
            ("score", row.metrics),
            ("row minus locked release", row.differences),
        ):
            for name, one in estimates.items():
                cells = numbers[row.name, kind, name]
                assert float(cells["value"]) == one.value
                assert float(cells["two_way_low"]) == one.two_way.low
                assert float(cells["by_date_high"]) == one.by_date.high
    chance = numbers["Locked release", "score", "mean_favourite_chance"]
    assert float(chance["value"]) == result.groups[0].favourite_chance


def test_no_other_file_has_a_number_of_the_groups(result: CycleResult) -> None:
    without = csv_files(result_of(replace(result.data, groups=())))
    found = csv_files(result)
    assert {name for name, text in found.items() if text != without[name]} == {"groups.csv"}


def test_a_candidate_is_not_scored_on_the_groups() -> None:
    data = with_groups(few_cycle(60, candidate=()), {SIDE_OUT_SINGLES: MIXED[:120]})
    plain = result_of(replace(data, candidate=None, plan=grouped({}).plan))
    assert "candidate" not in part(report(plain), TITLE)


def test_too_few_scored_matches_leave_only_the_counts(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory, no_flush: None
) -> None:
    publisher = Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("few")))
    data = with_groups(few_cycle(19), {SIDE_OUT_SINGLES: MIXED[:120]})
    found = publisher(data)
    assert set(found.files) == {"report.md"}
    assert found.result.groups == ()
    scored = part(found.text, "What was scored")
    singles = (
        "- Side-out singles: 120 matches in the window, of which 120 eligible and 120 predicted"
    )
    assert singles in scored and "- Rally singles: 0 matches" in scored
    assert TITLE not in headings(found.text)
    assert "no result for side-out singles, rally doubles or rally singles" in found.text
    assert not re.search(r"0\.\d{4}", found.text)
    enough = publisher(with_groups(few_cycle(20), {SIDE_OUT_SINGLES: MIXED[:120]}))
    assert "### Side-out singles" in enough.text
    # The sets of the groups are compared with those of the cycle's other reports.
    assert frozenset(one.match_id for one in data.groups[0].scored) in enough.sets
    with pytest.raises(ValueError, match="too few"):
        replace(found.result, groups=enough.result.groups)
