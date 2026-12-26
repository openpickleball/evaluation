# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import replace

from open_evaluation.cycle_data import CycleData
from open_evaluation.kept_answer import kept
from score_data import cycle_of, small_ledger


def test_an_answer_is_worked_out_once_for_each_cycle_in_a_row() -> None:
    asked = []

    @kept
    def scored(data: CycleData) -> int:
        asked.append(data)
        return len(data.scored)

    first = cycle_of(small_ledger())
    second = replace(first, scored=first.scored[:1])
    assert [scored(one) for one in (first, first, second, second, first)] == [
        len(first.scored),
        len(first.scored),
        1,
        1,
        len(first.scored),
    ]
    assert len(asked) == 3
