# SPDX-License-Identifier: AGPL-3.0-or-later
"""The result with no burn-in is a total, which must not give away a small group."""

from collections.abc import Sequence
from dataclasses import replace

import pytest
from open_engine import Match

from conftest import engine_match, player
from open_evaluation.engine_run import Prediction
from open_evaluation.information import Information, Measure
from open_evaluation.rows import Estimate
from test_hidden_groups import of_table, shown_groups
from test_information import cycle_with, foursome, informed


def played(newcomers: int, veterans: int, before: int = 5) -> list[Match]:
    """So many first matches in the window, and matches of four players with a history."""
    a, b = foursome(0)
    history = [engine_match(number, day=number, a=a, b=b) for number in range(before)]
    known = [engine_match(100 + n, day=11 + n % 20, a=a, b=b) for n in range(veterans)]
    new = [
        engine_match(300 + n, day=12 + n % 9, a=foursome(n + 1)[0], b=foursome(n + 1)[1])
        for n in range(newcomers)
    ]
    return [*history, *known, *new]


def compared(ledger: Sequence[Match]) -> tuple[Information, int]:
    """A parameter set's cycle in which a newcomer match has a chance of its own."""
    chances = {m.match_id: 0.8 if player(1) in m.team_a else 0.3 for m in ledger}
    locked = {key: Prediction(key, 0.6, chance) for key, chance in chances.items()}
    data = cycle_with(ledger, locked=locked, candidate=locked)
    data = replace(data, plan=replace(data.plan, rule="parameter-set"))
    return informed(data), len(data.scored)


def one_of(measures: Sequence[Measure], side: str = "Locked release") -> Measure:
    return next(one for one in measures if (one.side, one.measure) == (side, "brier"))


def test_one_newcomer_match_does_not_follow_from_the_total() -> None:
    found, scored = compared(played(newcomers=1, veterans=45))
    assert scored == 45
    total = one_of(of_table(found, "no_burn_in"))
    assert total.estimate.matches == 46
    if total.estimate.value is not None:
        # The scored set's own result is in rows.csv: 0.04 for each match.
        left = total.estimate.value * 46 - 45 * 0.04
        assert left != pytest.approx(0.49), "the newcomer match's score was worked out"
    assert total == replace(total, estimate=Estimate(46, None, None, None), withheld=True)


@pytest.mark.parametrize(
    ("newcomers", "before", "shown"),
    [(0, 5, True), (1, 5, False), (19, 5, False), (20, 5, True), (20, 4, False), (0, 1, False)],
)
def test_the_total_needs_every_group_of_new_players_to_be_empty_or_large(
    newcomers: int, before: int, shown: bool
) -> None:
    found, _ = compared(played(newcomers, veterans=45, before=before))
    measures = of_table(found, "no_burn_in")
    assert len(measures) == 6
    assert all((one.estimate.value is not None) is shown for one in measures)
    assert all(one.withheld is not shown for one in measures)


@pytest.mark.parametrize("rule", ["none", "parameter-set"])
def test_a_small_experience_group_hides_no_other(rule: str) -> None:
    ledger = played(newcomers=1, veterans=45)
    found = compared(ledger)[0] if rule == "parameter-set" else informed(cycle_with(ledger))
    measures = of_table(found, "experience")
    assert shown_groups(measures) == {"5 or more"}
    assert not any(one.withheld for one in measures)
