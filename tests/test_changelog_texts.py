# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the changelog entry takes from outside, and what it says of a candidate without a test."""

import csv
import io
import json
from dataclasses import replace

import pytest

from open_evaluation.change_caps import CapMove, moves_csv
from open_evaluation.changelog import Public, entry
from open_evaluation.cycle_plan import ApprovedMove
from test_changelog import moved_template, parts, public, section

__all__ = ["moved_template", "parts", "public"]  # fixtures

NEW = "none for a new setting"
TEXTS = [
    "fast\u00a0mode",
    'a "quoted" \\ text',
    "two\nlines",
    "\u2028",
    "\ud800",
    "caf\u00e9",
    " x ",
]


def with_move(public: Public, value: object, approved: object) -> Public:
    move = ApprovedMove("mode", None, approved, "An example.")
    table = moves_csv((), [CapMove("mode", NEW, None, value)])
    return replace(
        public,
        plan=replace(public.plan, approved_moves=(move,)),
        tables=dict(public.tables) | {"change-caps.csv": table},
    )


def approval(given: Public) -> str:
    [line] = [one for one in entry(given).splitlines() if one.startswith("| `mode` ")]
    return line.split(" | ")[-1]


@pytest.mark.parametrize("value", [*TEXTS, ["a", 1, True, None], {"k": 0.1}, 0.1079136690647482])
def test_a_value_comes_back_from_the_table_exactly(value: object) -> None:
    table = moves_csv((), [CapMove("mode", NEW, value, None)])
    assert table.isascii()
    [row] = csv.DictReader(io.StringIO(table))
    assert (json.loads(row["from"]), json.loads(row["to"])) == (value, None)


@pytest.mark.parametrize("value", TEXTS)
def test_an_approved_text_is_shown_as_approved(value: str, public: Public) -> None:
    assert approval(with_move(public, value, value)).startswith("yes, null to ")


def test_two_texts_that_look_alike_are_not_the_same(public: Public) -> None:
    given = with_move(public, "fast mode", "fast\u00a0mode")
    assert approval(given).startswith("no, the plan approves only null to ")


@pytest.mark.parametrize("scored", [6, 24])
def test_a_candidate_with_too_few_matches_was_not_compared(scored: int, public: Public) -> None:
    record = replace(public.record, criteria=(), outcome="too_few_matches", scored_matches=scored)
    tables = {} if scored == 6 else {"rating-shifts.csv": public.tables["rating-shifts.csv"]}
    result = section(entry(replace(public, record=record, tables=tables)), "Rule and result")
    assert "match by match" not in result
    assert "was compared" not in result
    assert "The candidate was not compared with the locked release" in result


@pytest.mark.parametrize("reason", ["::warning::x", "::error file=a::x", "##[error]x", "# x"])
def test_no_line_starts_with_a_text_of_the_plan(reason: str, public: Public) -> None:
    moves = tuple(replace(one, reason=reason) for one in public.plan.approved_moves)
    plan = replace(public.plan, reason=reason, approved_moves=moves)
    text = entry(replace(public, plan=plan))
    assert "The plan gives this reason: " in section(text, "Reason")
    assert not any(
        line.lstrip().startswith(("::", "##[", "\\#", "# ")) for line in text.split("\n")
    )
