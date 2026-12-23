# SPDX-License-Identifier: AGPL-3.0-or-later
from small import SMALL_BEHAVIOR, SMALL_GAMING, SMALL_SIZES, small_results

from open_evaluation.simulations.behavior import BehaviorSizes, run_drift
from open_evaluation.simulations.gaming import GamingSizes, run_farming
from open_evaluation.simulations.suite import Sizes, run


def test_the_number_of_jobs_does_not_change_a_result() -> None:
    assert run(0, 2, 2, SMALL_SIZES) == small_results()


def test_a_result_is_that_of_its_scenario() -> None:
    results = small_results()
    assert (results.seed, results.replicates, results.sizes) == (0, 2, SMALL_SIZES)
    assert results.drift == run_drift(0, 2, SMALL_BEHAVIOR)
    assert results.farming == run_farming(0, 2, SMALL_GAMING)


def test_the_default_sizes_are_the_published_ones() -> None:
    assert Sizes() == Sizes(BehaviorSizes(), GamingSizes())
