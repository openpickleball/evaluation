# SPDX-License-Identifier: AGPL-3.0-or-later
import random

import pytest

from open_evaluation.eligibility import SIDE_OUT_DOUBLES, SIDE_OUT_SINGLES
from open_evaluation.intervals import two_way_interval
from open_evaluation.simulations import match_count_study as study
from open_evaluation.simulations.shared_intervals import SharedIntervals


@pytest.mark.parametrize("group", [SIDE_OUT_DOUBLES, SIDE_OUT_SINGLES])
def test_shared_draws_give_the_methods_interval(group):
    rng = random.Random("other")
    world = study.World("test", clubs=5)
    matches = [study._Played(match) for match in study.play_world(rng, world, group, 300)]
    rng.shuffle(matches)
    shared = SharedIntervals(matches)
    for _ in range(3):
        values = [rng.gauss(0.001, 0.05) for _ in matches]
        ours, theirs = shared.interval(values), two_way_interval(matches, values)
        assert ours.estimate == theirs.estimate
        assert ours.low == pytest.approx(theirs.low, abs=1e-13)
        assert ours.high == pytest.approx(theirs.high, abs=1e-13)
