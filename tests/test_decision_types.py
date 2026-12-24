# SPDX-License-Identifier: AGPL-3.0-or-later
"""A decision holds plain true and false, whatever kind of number the bounds are."""

import numpy as np
import pytest

from open_evaluation.criteria import decide
from open_evaluation.cycle_plan import Rule
from open_evaluation.intervals import Interval


@pytest.mark.parametrize("rule", ["feature", "parameter-set"])
@pytest.mark.parametrize(("low", "passed"), [(-1.0, False), (1.0, True)])
def test_a_numpy_bound_decides_as_a_plain_one(rule: Rule, low: float, passed: bool) -> None:
    bound = Interval(np.float64(0.0), np.float64(low), np.float64(2.0))
    decision = decide(
        rule=rule,
        brier=bound,
        log_loss=bound,
        caps="within",
        reason="Why",
        ships_directly=True,
        still_current=True,
    )
    assert decision.outcome == ("ships" if passed else "does_not_ship")
    tested = [one for one in decision.criteria if one.name in ("gain", "non_inferiority")]
    assert tested
    assert all(one.passed is passed for one in tested)
