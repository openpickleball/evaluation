# SPDX-License-Identifier: AGPL-3.0-or-later
"""METHOD.md has the values of the rule on a rating gap that the code uses."""

import math
from pathlib import Path

import pytest

from open_evaluation.eligibility import BURN_IN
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
        "counted matches, the report gives the average estimate of these players beside their "
        "average rating, for information only, each rounded to one decimal. With fewer it gives "
        "neither,"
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
