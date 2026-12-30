# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report gives the true reason why a group has no result, and why a baseline is not tuned."""

from dataclasses import replace

import pytest

from group_data import grouped, with_players
from open_evaluation.cycle_result import CycleResult
from open_evaluation.eligibility import RALLY_DOUBLES, SIDE_OUT_SINGLES, Group
from open_evaluation.rows import Table
from report_data import result_of
from segment_data import Played
from test_cycle_report import part, report

MANY = [Played(chance=0.7, default=0.6, won=n % 3 > 0) for n in range(120)]
FEW_MATCHES = "because fewer than 100 matches"
FEW_PLAYERS = "because fewer than 20 different players"
NO_RESULT = "because fewer than 20 matches of side-out doubles were scored"
PARTS = ("Singles and rally matches", "Limitations")


def says(text: str, name: str) -> str:
    """The sentence that says why this group has no result."""
    found = [one for one in text.replace("\n", " ").split(". ") if "has no result for" in one]
    [sentence] = [one for one in found if name in one]
    return sentence


@pytest.mark.parametrize("title", PARTS)
def test_each_group_without_a_result_has_its_own_reason(title: str) -> None:
    data = grouped({SIDE_OUT_SINGLES: MANY, RALLY_DOUBLES: MANY[:99]})
    text = part(report(result_of(with_players(data, SIDE_OUT_SINGLES, 19))), title)
    singles, rally = says(text, "side-out singles"), says(text, "rally doubles")
    assert FEW_PLAYERS in singles and FEW_MATCHES not in singles
    assert FEW_MATCHES in rally and FEW_PLAYERS not in rally
    assert says(text, "rally singles") == rally
    assert NO_RESULT not in text
    # The number of players could point to them.
    assert "19" not in singles


def test_a_cycle_without_a_result_gives_that_as_the_reason() -> None:
    data = grouped({SIDE_OUT_SINGLES: MANY}, [Played()] * 19)
    result = replace(
        result_of(grouped({})),
        data=data,
        table=None,
        information=None,
        comparison=None,
        sections=(),
        groups=(),
    )
    text = part(report(result), "Limitations")
    for name in ("side-out singles", "rally doubles", "rally singles"):
        assert NO_RESULT in says(text, name)
    assert FEW_MATCHES not in text and FEW_PLAYERS not in text


def tuned(table: Table) -> Table:
    """The table as if its history had been large enough."""
    return replace(
        table,
        tuned={
            name: replace(one, fitted=replace(one.fitted, tuned=True))
            for name, one in table.tuned.items()
        },
    )


def result_with(*names: Group | str) -> CycleResult:
    """A report on side-out doubles and two groups, of which these have tuned baselines."""
    result = result_of(grouped({SIDE_OUT_SINGLES: MANY, RALLY_DOUBLES: MANY}))
    groups = tuple(
        replace(one, table=tuned(one.table)) if one.group in names else one for one in result.groups
    )
    table = tuned(result.table) if "main" in names else result.table
    return replace(result, table=table, groups=groups)


def untuned(result: CycleResult) -> str:
    text = part(report(result), "Limitations")
    return " ".join(line for line in text.splitlines() if "default settings" in line)


def test_the_limitation_on_tuning_names_the_groups_for_which_it_holds() -> None:
    only_group = untuned(result_with("main", SIDE_OUT_SINGLES))
    assert "rally doubles" in only_group
    assert "side-out doubles" not in only_group and "side-out singles" not in only_group
    only_main = untuned(result_with(SIDE_OUT_SINGLES, RALLY_DOUBLES))
    assert "side-out doubles" in only_main
    assert "rally doubles" not in only_main and "side-out singles" not in only_main
    everyone = untuned(result_with())
    for name in ("side-out doubles", "side-out singles", "rally doubles"):
        assert name in everyone
    assert untuned(result_with("main", SIDE_OUT_SINGLES, RALLY_DOUBLES)) == ""
