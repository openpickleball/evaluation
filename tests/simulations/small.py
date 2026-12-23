# SPDX-License-Identifier: AGPL-3.0-or-later
"""The small scenario sizes that the goldens in tests/parity/simulations-seed0.csv have."""

from open_evaluation.simulations.behavior import BehaviorSizes
from open_evaluation.simulations.gaming import GamingSizes

SMALL_BEHAVIOR = BehaviorSizes(
    pool_sizes=(16, 32),
    recovery_nights=3,
    established_nights=3,
    newcomer_nights=6,
    settle_window=8,
    drift_nights=14,
    isolation_nights=4,
    cross_rates=(0, 1, 4),
)
SMALL_GAMING = GamingSizes(
    carry_nights=4,
    lopsided_nights=5,
    lopsided_burn_in=2,
    sandbag_established=3,
    sandbag_tank=2,
    sandbag_after=4,
    farm_established=3,
    farm_nights=3,
    collusion_established=3,
    collusion_sizes=(4, 8),
    closed_established=3,
    closed_nights=3,
)
