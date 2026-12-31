# SPDX-License-Identifier: AGPL-3.0-or-later
import pickle
import random

import pytest
from open_engine import ScoringType

from open_evaluation.eligibility import RALLY_DOUBLES, SIDE_OUT_DOUBLES, SIDE_OUT_SINGLES, eligible
from open_evaluation.intervals import Interval
from open_evaluation.simulations import match_count_study as study

WORLD = study.World("test", clubs=5, step_sd=0.05)


@pytest.mark.parametrize("group", [SIDE_OUT_DOUBLES, SIDE_OUT_SINGLES, RALLY_DOUBLES])
def test_a_world_has_enough_matches_of_its_group(group):
    # As a process of the study gets it.
    group = pickle.loads(pickle.dumps(group))
    ledger = study.play_world(random.Random("other"), WORLD, group, 300)
    assert len(eligible(ledger, study.LOCKED, group=group)) >= 300
    assert all(group.has(match) for match in ledger)


def test_a_changed_calibration_is_the_engines_own():
    ledger = study.play_world(random.Random("other"), WORLD, SIDE_OUT_DOUBLES, 200)
    scored = eligible(ledger, study.LOCKED)[:200]
    declared = study.LOCKED.win_calibration_by_scoring[ScoringType.SIDE_OUT]
    plain = study.predictions(ledger, study.changed((1.2, 1.0)), SIDE_OUT_DOUBLES, scored)
    both = study.predictions(ledger, study.changed((1.2, 0.8)), SIDE_OUT_DOUBLES, scored)
    for one, other in zip(plain, both, strict=True):
        ours = study.calibrate_win_probability(one.win_probability_raw, declared * 0.8)
        assert ours == pytest.approx(other.win_probability, abs=1e-12)


@pytest.mark.parametrize(
    ("brier", "log", "passes"),
    [
        (Interval(0.002, 0.0001, 0.004), Interval(0, -1, 1), True),
        (Interval(0.002, -0.001, 0.004), Interval(0.01, 0.001, 0.02), True),
        (Interval(0.002, 0.0, 0.004), Interval(0, 0.0, 1), False),
        (Interval(0.0009, 0.0001, 0.002), Interval(0.01, 0.001, 0.02), False),
        (Interval(0.002, -0.005, 0.009), Interval(0.01, 0.001, 0.02), False),
    ],
)
def test_the_rule(brier, log, passes):
    assert study.ships(brier, log) is passes


def test_the_design_is_fixed():
    assert (study.SEED, study.Sizes().leagues) == (20261231, 200)
    assert len(study.GRID) == 25
    assert len(study.EDGES) == 8
    assert len(study.tasks(1, study.Sizes(2))) == 2 * (5 + 5 + 9)


def test_a_world_without_enough_matches_stops(monkeypatch):
    monkeypatch.setattr(study, "MOST_WEEKS", 5)
    with pytest.raises(RuntimeError, match="too few eligible matches"):
        study.play_world(random.Random("other"), WORLD, SIDE_OUT_DOUBLES, 5000)
