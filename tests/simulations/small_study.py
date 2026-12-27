# SPDX-License-Identifier: AGPL-3.0-or-later
"""Results of the self-reported study: of a tiny run, and made up for every world."""

from collections.abc import Callable, Sequence
from dataclasses import fields, replace
from functools import cache

import pytest

from open_evaluation.intervals import Interval
from open_evaluation.simulations import self_reported
from open_evaluation.simulations.gaming import GamingSizes
from open_evaluation.simulations.self_reported import (
    PARTS,
    PRESENT,
    SETTINGS,
    CostRow,
    SelfReportedResults,
    SelfReportedSizes,
    run_self_reported,
)
from open_evaluation.simulations.study import (
    BASES,
    PLAYED,
    BestRow,
    ContrastRow,
    ErrorRow,
    FitRow,
    Means,
    Part,
    ScoreRow,
    StudyResults,
    StudySizes,
    comparisons_in,
    verdict,
)
from open_evaluation.simulations.summary import Band

SMALL_SEED = 7
SMALL_SIZES = SelfReportedSizes(
    StudySizes(tuning=1, test=2, nights=4),
    cost_replicates=1,
    cost=replace(
        GamingSizes(), collusion_background=8, collusion_established=1, collusion_sizes=(3, 6)
    ),
)


def _with_worlds(part: Part, *names: str) -> Part:
    return replace(part, worlds=tuple(world for world in part.worlds if world.name in names))


# Two worlds of each part, with every setting.
FEW_WORLDS = (
    _with_worlds(PARTS[0], "as league: fixed skill", "fabricated: changing skill"),
    _with_worlds(PARTS[1], "fixed pairs: lasting edge", "mixed pool: noisier"),
)


@cache
def small_study() -> SelfReportedResults:
    """A run in this process."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(self_reported, "PARTS", FEW_WORLDS)
        return run_self_reported(SMALL_SEED, SMALL_SIZES, 1)


BETTER = Interval(0.003, 0.001, 0.005)
WORSE = Interval(-0.003, -0.005, -0.001)
SMALL_DIFFERENCE = Interval(0.0002, -0.0001, 0.0005)
OPEN = Interval(0.004, -0.001, 0.009)


def made_up(
    interval: Callable[[str, str, bool], Interval],
    *,
    best: str = PRESENT,
    parts: Sequence[Part] = PARTS,
    at_bound: bool = False,
    look: tuple[float, ...] = (0.3, 10.0, 0.1, 5.0, 100.0, 10.0, 5.0, 0.0, 0.0, 0.0),
) -> SelfReportedResults:
    """Results in which each comparison has the interval of its world, setting and measure."""
    runs = [
        (part, world, base.name, setting.name)
        for part in parts
        for world in part.worlds
        for base in BASES
        for setting in part.settings
    ]
    contrasts = []
    for part, world, base, setting in runs:
        for place in world.places if setting != PRESENT else ():
            for second in (False, True):
                found = interval(world.name, setting, second)
                contrasts.append(
                    ContrastRow(
                        part.name,
                        world.name,
                        base,
                        place,
                        setting,
                        second,
                        found,
                        found,
                        verdict(found),
                    )
                )
    means = Means(**{field.name: 0.2 for field in fields(Means)})
    study = StudyResults(
        seed=SMALL_SEED,
        sizes=StudySizes(tuning=50, test=200, nights=26),
        compared=comparisons_in(parts),
        fits=tuple(FitRow(p.name, w.name, b, s, 0.5, at_bound) for p, w, b, s in runs),
        bests=tuple(
            BestRow(p.name, w.name, b, place, best, len(p.settings))
            for p, w, b, s in runs
            if s == PRESENT
            for place in w.places
        ),
        scores=tuple(
            ScoreRow(p.name, w.name, b, place, s, 200, 1000, 50, means)
            for p, w, b, s in runs
            for place in dict.fromkeys((PLAYED, *w.places))
        ),
        contrasts=tuple(contrasts),
        errors=tuple(ErrorRow(p.name, w.name, b, s, 0.3, None, None) for p, w, b, s in runs),
        looks={(p.name, w.name): (look,) for p in parts for w in p.worlds},
    )
    band = Band(0.1, 0.0, 0.2)
    cost = tuple(
        CostRow(base.name, name, count, 0.5, band, band)
        for base in BASES
        for name in SETTINGS
        for count in GamingSizes().collusion_sizes
    )
    return SelfReportedResults(study, SelfReportedSizes(), cost)
