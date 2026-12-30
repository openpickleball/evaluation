# SPDX-License-Identifier: AGPL-3.0-or-later
"""METHOD.md says of the groups of matches what the code does."""

import re
from pathlib import Path

import pytest
from open_engine import Config, ScoringType

from open_evaluation.criteria import NEARLY_ALL_EVEN
from open_evaluation.cycle_data import MIN_GROUP_MATCHES, MIN_GROUP_PLAYERS, MIN_MATCHES
from open_evaluation.eligibility import BURN_IN, GROUPS, SINGLES_FAMILY
from open_evaluation.stand_outs import SAME

METHOD = (Path(__file__).parent.parent / "METHOD.md").read_text(encoding="utf-8")


def section(number: int) -> str:
    return re.split(r"^## ", METHOD, flags=re.MULTILINE)[number + 2]


def test_section_3_has_the_groups_of_the_code() -> None:
    assert section(3).startswith("3. ")
    rows = [line for line in section(3).splitlines() if line.startswith("| ")][1:]
    expected = []
    for group in GROUPS:
        players = "singles" if group.formats == SINGLES_FAMILY else "doubles"
        expected.append((group.name, players, f"`{group.scoring.value}`"))
    found = [tuple(cell.strip() for cell in row.split("|")[1:4]) for row in rows]
    assert [(name.lower(), *rest) for name, *rest in found if name != "---"] == expected


def test_the_numbers_of_the_rules_are_those_of_the_code() -> None:
    assert f"each of its players has at least {BURN_IN} earlier counted matches" in section(3)
    assert f"at least {MIN_GROUP_MATCHES} scored matches" in section(3)
    assert f"at least {MIN_GROUP_PLAYERS} different players" in section(3)
    assert f"fewer than {MIN_MATCHES} scored matches of side-out doubles" in section(3)


def test_the_limit_for_equal_chances_is_that_of_the_code() -> None:
    assert f"within one millionth ({SAME:f}) of each other" in section(3)
    assert "within one millionth" in section(7)


@pytest.mark.parametrize("name", ["v1", "v2"])
def test_section_4_has_the_calibration_of_each_scoring(name: str) -> None:
    values = Config.published(name).win_calibration_by_scoring
    assert f"side-out `a` = {values[ScoringType.SIDE_OUT]}" in section(4)
    assert f"rally `a` = {values[ScoringType.RALLY]}" in section(4)


def test_no_rule_for_every_group_speaks_of_four_players() -> None:
    assert "four players" not in section(3)
    assert "four players" not in section(7)


def test_the_sentence_for_calls_that_are_nearly_all_even_is_that_of_the_code() -> None:
    assert f'"{NEARLY_ALL_EVEN}"' in section(9)


def test_every_section_on_the_main_table_has_its_rule() -> None:
    few = f"1 to {MIN_MATCHES - 1}"
    assert f"all but {few} of the scored matches of side-out doubles even" in section(3)
    # The rule on two systems is said once, for side-out doubles and for the other groups.
    assert f"equal those of the locked release in all but {few} of the matches" in section(7)
    assert f"differ in only {few} of the matches that either of them predicted" in section(7)
    assert "The candidate beside the locked release follows the same rules" in section(7)
    assert "Each experience group follows the rules of section 7" in section(11)
    assert "the accuracy of two systems, a reader" not in section(10)
