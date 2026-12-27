# SPDX-License-Identifier: AGPL-3.0-or-later
from open_evaluation.intervals import Interval
from open_evaluation.simulations.study import Verdict, verdict


def test_the_verdict_takes_another_bar_and_keeps_the_present_one_as_its_default() -> None:
    small = Interval(0.003, 0.001, 0.005)
    assert verdict(small) is Verdict.BETTER
    assert verdict(small, 0.02) is Verdict.NO_MATERIAL_DIFFERENCE
    assert verdict(small, 0.004) is Verdict.NOT_SETTLED
