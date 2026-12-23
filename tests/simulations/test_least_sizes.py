# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import replace
from pathlib import Path

from open_evaluation.simulations.behavior import BehaviorSizes
from open_evaluation.simulations.figures import draw_figures
from open_evaluation.simulations.gaming import GamingSizes
from open_evaluation.simulations.report import CSV_NAMES, csv_files, markdown
from open_evaluation.simulations.suite import Sizes, run

LEAST = Sizes(
    BehaviorSizes(
        pool_sizes=(4,),
        recovery_nights=1,
        established_nights=1,
        newcomer_nights=1,
        settle_window=1,
        drift_nights=2,
        isolation_nights=1,
        cross_rates=(0, 36),
    ),
    GamingSizes(
        carry_background=2,
        carry_nights=1,
        carry_fractions=(0.0, 1.0),
        lopsided_players=4,
        lopsided_nights=1,
        lopsided_burn_in=0,
        sandbag_background=3,
        sandbag_established=1,
        sandbag_tank=1,
        sandbag_after=1,
        farm_background=4,
        farm_weak=3,
        farm_established=1,
        farm_nights=1,
        collusion_background=8,
        collusion_established=1,
        collusion_sizes=(1,),
        closed_league=4,
        closed_established=1,
        closed_nights=1,
        closed_sizes=(4,),
    ),
)


def test_the_least_sizes_can_be_run_and_reported(tmp_path: Path) -> None:
    results = run(0, 1, 1, LEAST)
    assert markdown(results)
    assert csv_files(results).keys() == set(CSV_NAMES)
    assert len(draw_figures(results, tmp_path)) == 7


def test_the_weak_players_can_be_the_whole_background() -> None:
    sizes = GamingSizes()
    assert replace(sizes, farm_weak=sizes.farm_background).farm_weak == 32
