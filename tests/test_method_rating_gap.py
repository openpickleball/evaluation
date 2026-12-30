# SPDX-License-Identifier: AGPL-3.0-or-later
"""METHOD.md has the values of the rule on a rating gap that the code uses."""

import math
from pathlib import Path

import pytest
from open_engine import Config

from open_evaluation.eligibility import BURN_IN
from open_evaluation.intervals import LEAST_SHOWN_DATES
from open_evaluation.rating_gap import (
    LARGEST_DIFFERENCE,
    LEAST_MATCHES,
    LEAST_PLAYERS,
    LEAST_USABLE,
    RANGE,
    WIDEST,
    Outcome,
    share_at,
)

ROOT = Path(__file__).parent.parent
TITLE = "### What would reopen the meaning of a rating gap"


@pytest.fixture(scope="module")
def rule() -> str:
    """The part of section 11 with the rule."""
    method = (ROOT / "METHOD.md").read_text(encoding="utf-8")
    _, found, rest = method.partition("\n## 11. Information-only results\n")
    _, titled, rest = rest.partition("\n## 12.")[0].partition(f"\n{TITLE}\n")
    assert found and titled, "section 11 has no rule on a rating gap"
    return rest


def share_against(points: int) -> float:
    """The share of points of the team that wins 11 to so many."""
    return share_at(math.log(11 / points))


def test_the_table_has_every_outcome_with_the_values_of_the_code(rule: str) -> None:
    low, high = RANGE
    assert (f"{share_against(5):.0%}", f"{share_against(3):.0%}") == (f"{low:.0%}", f"{high:.0%}")
    when = {
        Outcome.NOT_ENOUGH: (
            f"Fewer than {LEAST_PLAYERS} players with an estimate and at least {LEAST_MATCHES} "
            f"counted matches, fewer than {LEAST_USABLE:,} usable matches, no result of the "
            f"calculation, or a 95% interval wider than {WIDEST}"
        ),
        Outcome.DISAGREE: (
            "The check, which uses no rating, has no result or differs by more than "
            f"{LARGEST_DIFFERENCE}"
        ),
        Outcome.ABOVE: f"The whole interval is above {high:.0%} of the points (about 11-3)",
        Outcome.BELOW: f"The whole interval is below {low:.0%} of the points (about 11-5)",
        Outcome.NO_LARGE_MISS: "Otherwise",
    }
    # The first line that applies is the result, so the order is part of the rule.
    rows = [line for line in rule.splitlines() if line.startswith("| ")][2:]
    assert rows == [f"| {one.capitalize()} | {when[one]} |" for one in Outcome]


def test_a_usable_match_needs_the_burn_in_of_the_code(rule: str) -> None:
    assert (
        f"A usable match is a counted match in which every player has at least {BURN_IN} earlier "
        "matches, counted as in section 3 in the match's rating format, with at least one "
        "estimate on each team."
    ) in rule


def test_the_rule_says_what_a_counted_match_is(rule: str) -> None:
    """Section 3 counts every match of the export, and the rule does not."""
    assert (
        "Here a counted match is side-out doubles in a game format of section 3 that the locked "
        "release rated and did not decline, burn-in included. Rally and singles matches do not "
        f"count toward the {LEAST_MATCHES}."
    ) in rule


def test_the_averages_need_as_many_players_as_a_verdict(rule: str) -> None:
    """The average of fewer players could show the estimate of a single one."""
    assert (
        f"When at least {LEAST_PLAYERS} players have an estimate and at least {LEAST_MATCHES} "
        "counted matches, the report gives the average estimate of these players beside "
    ) in rule
    assert (
        "each rounded to one decimal. With fewer it gives neither, so that no two reports show "
        "the estimate of a single player."
    ) in rule


def test_the_declared_share_is_that_of_a_game_of_11_4(rule: str) -> None:
    assert f"about 11-4, which is {share_against(4):.0%} of the points" in rule


def test_the_shares_that_the_widest_interval_can_find(rule: str) -> None:
    """An interval is symmetric in log-odds, so the share is the middle of its ends there."""
    low, high = RANGE

    def middle(start: float, end: float) -> float:
        return share_at(sum(math.log(share / (1 - share)) for share in (start, end)) / 2)

    unseen = f"below about {middle(low - WIDEST, low):.0%} or above about "
    assert f"{unseen}{middle(high, high + WIDEST):.0%}." in rule


def test_the_units_cancel_except_at_both_ends_of_the_scale(rule: str) -> None:
    """The parameter set v2 moves both ends of the scale, and not only the lowest rating."""
    old, new = Config.published("v1"), Config.published("v2")
    [factor] = {
        new.scale_by_scoring[scoring] / scale for scoring, scale in old.scale_by_scoring.items()
    }

    def in_new_units(rating: float) -> float:
        return new.default_rating + factor * (rating - old.default_rating)

    assert in_new_units(old.min_rating) < new.min_rating
    assert in_new_units(old.max_rating) > new.max_rating
    assert (
        "which cancel in the calculation except where a rating is cut off at an end of the scale,"
    ) in rule


def test_a_cycle_that_ended_without_a_result_has_no_official_report(rule: str) -> None:
    """It can still have the report of a deviation (section 14)."""
    assert (
        "A cycle that is declared ended without a result has no official report and is skipped."
    ) in rule


def test_two_reports_are_in_a_row_by_cycle_number(rule: str) -> None:
    """A later cycle can be scored first, and that must not change which reports are neighbours."""
    assert (
        "The two have to be consecutive by cycle number, not by the order in which the cycles "
        "were scored: any other result in between,"
    ) in rule
    assert (
        "While a cycle between the two has neither an official report nor such a declaration, "
        "the rule waits for it."
    ) in rule
    assert "It never waits for a cycle with a lower number than both." in rule


def test_what_the_study_found_is_the_typical_error(rule: str) -> None:
    assert (
        "the typical error (the median) was within 2 points of share for each of the nine kinds "
        "of league with mixed courts, or with three groups by level or by current rating, where "
        "nothing else was unusual, with true results of 11-3, 11-4 and 11-5 ("
    ) in rule
    assert "That holds for" not in rule


def test_the_average_rating_is_that_of_the_locked_release(rule: str) -> None:
    assert (
        "beside the average of their doubles ratings under the locked release at the cycle's "
        "stopping date, for information only, each rounded to one decimal."
    ) in rule


def test_no_sentence_says_that_the_file_is_not_read() -> None:
    for name in ("METHOD.md", "README.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "reads `estimates.csv` yet" not in text
        assert "reads real estimates yet" not in text


def test_the_method_says_how_the_shares_are_published(rule: str) -> None:
    assert "whole percentages, and only in `report.md`" in rule
    assert "The unrounded numbers decide the result" in rule
    assert f"fewer than {LEAST_SHOWN_DATES} dates" in rule
    assert "`rating_gap`" in rule


def test_the_method_says_what_the_shares_can_give_away(rule: str) -> None:
    """What was measured, and what is accepted without a check of every combination."""
    assert (
        "six invented leagues of 800 players with mixed courts, each read at 2,500 usable matches "
        "and each with a verdict, under `v1`"
    ) in rule
    assert "all ratings were worked out again, in 600 tries" in rule
    assert (
        "0.15 points for the main share, 0.27 for an end of the interval and 0.14 for the check"
    ) in rule
    assert "the main share in 4 of the 600 tries, the check in 9, the low end in 35" in rule
    assert "the largest moves of these tries and not a bound" in rule
    assert "We accept" in rule
    # An earlier measurement kept the later ratings as they were.
    assert "935" not in rule and "so there it is less" not in rule


def test_the_method_says_when_two_reports_carry_the_privacy_warning(rule: str) -> None:
    assert "only when both show a share" in rule
    assert "The two counts and the two averages alone never cause it." in rule


def test_the_introduction_names_every_section_that_accepts_a_case() -> None:
    method = (ROOT / "METHOD.md").read_text(encoding="utf-8")
    assert "Some cases are accepted all the same, and sections 3, 7, 10 and 11 say which." in method


def test_only_a_report_with_a_share_says_what_the_comparison_can_find(rule: str) -> None:
    assert "Every report that shows a share says so." in rule


def test_the_method_says_what_happens_without_a_good_file() -> None:
    method = (ROOT / "METHOD.md").read_text(encoding="utf-8")
    _, found, rest = method.partition("\n### The file `estimates.csv`\n")
    part = rest.partition("\n### ")[0]
    assert found
    assert "A missing file does not stop a score" in part
    assert "A file that breaks a rule of this section stops" in part
    assert "The first logged run of a cycle fixes the file" in part
