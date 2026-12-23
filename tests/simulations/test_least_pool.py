# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest

from open_evaluation.simulations.behavior import BehaviorSizes, run_recovery


def test_a_pool_of_one_court_is_refused() -> None:
    """Its four ratings can all be equal after a night, which leaves nothing to rank."""
    with pytest.raises(ValueError, match="^pool_sizes "):
        BehaviorSizes(pool_sizes=(16, 4))


def test_the_least_pool_can_be_ranked_in_every_replicate() -> None:
    sizes = BehaviorSizes(pool_sizes=(8,), recovery_nights=1)
    assert {row.n_players for row in run_recovery(0, 20, sizes).rows} == {8}
