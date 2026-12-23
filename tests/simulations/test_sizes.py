# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sizes that cannot be played, or that the report would describe wrongly, are refused."""

import pytest

from open_evaluation.simulations.behavior import BehaviorSizes
from open_evaluation.simulations.gaming import GamingSizes


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("pool_sizes", ()),
        ("pool_sizes", (0,)),
        ("pool_sizes", (16, 18)),
        ("pool_sizes", (16, 16)),
        ("recovery_nights", 0),
        ("established_nights", 0),
        ("newcomer_nights", 0),
        ("settle_window", 0),
        ("settle_window", 100),  # as many as the newcomers' matches
        ("drift_nights", 1),
        ("isolation_nights", 0),
        ("cross_rates", ()),
        ("cross_rates", (-1,)),
        ("cross_rates", (0, 37)),
        ("cross_rates", (1, 1)),
    ],
)
def test_a_wrong_behavior_size_is_named(field: str, value: object) -> None:
    with pytest.raises(ValueError, match=f"^{field} "):
        BehaviorSizes(**{field: value})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("carry_background", 0),
        ("carry_background", 24),
        ("carry_nights", 0),
        ("carry_fractions", ()),
        ("carry_fractions", (0.0, 0.5)),
        ("carry_fractions", (0.5, 1.0)),
        ("carry_fractions", (0.0, 1.0, 1.5)),
        ("carry_fractions", (-0.5, 0.0, 1.0)),
        ("carry_fractions", (0.0, 0.0, 1.0)),
        ("lopsided_players", 0),
        ("lopsided_players", 30),
        ("lopsided_nights", 0),
        ("lopsided_burn_in", -1),
        ("lopsided_burn_in", 30),  # as many as the nights
        ("sandbag_background", 2),
        ("sandbag_established", 0),
        ("sandbag_tank", 0),
        ("sandbag_after", 0),
        ("farm_background", 0),
        ("farm_background", 33),
        ("farm_weak", 2),
        ("farm_weak", 33),  # more than the background
        ("farm_established", 0),
        ("farm_nights", 0),
        ("collusion_background", 4),
        ("collusion_background", 22),
        ("collusion_established", 0),
        ("collusion_sizes", ()),
        ("collusion_sizes", (0,)),
        ("collusion_sizes", (10, 10)),
        ("closed_league", 0),
        ("closed_league", 22),
        ("closed_established", 0),
        ("closed_nights", 0),
        ("closed_sizes", ()),
        ("closed_sizes", (0,)),
        ("closed_sizes", (4, 6)),
        ("closed_sizes", (4, 4)),
    ],
)
def test_a_wrong_gaming_size_is_named(field: str, value: object) -> None:
    with pytest.raises(ValueError, match=f"^{field} "):
        GamingSizes(**{field: value})
