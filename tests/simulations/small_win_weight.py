# SPDX-License-Identifier: AGPL-3.0-or-later
"""A tiny run of the study of win_weight and bridges, on a few worlds and a short season."""

from dataclasses import replace
from functools import cache

import pytest

from open_evaluation.simulations import win_weight_study as study
from open_evaluation.simulations.pool_leagues import Season
from open_evaluation.simulations.win_weight_study import Part, Sizes, WinWeightResults

SMALL_SEED = 7
SMALL_SIZES = Sizes(tuning=1, test=2, season=Season(nights=11, event=6, thrown=2))


def only(part: Part, *names: str) -> Part:
    found = tuple(world for world in part.worlds if world.name in names)
    assert len(found) == len(names)
    return replace(part, worlds=found)


FEW_PARTS = (
    only(study.WIN_WEIGHT, "as league", "closing skill"),
    only(study.BRIDGES, "three a night", "loose pool", "fed wins"),
)


@cache
def small_win_weight() -> WinWeightResults:
    """A run in this process."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(study, "PARTS", FEW_PARTS)
        return study.run_win_weight(SMALL_SEED, SMALL_SIZES, 1)
