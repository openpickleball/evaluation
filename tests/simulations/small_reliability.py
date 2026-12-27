# SPDX-License-Identifier: AGPL-3.0-or-later
"""Results of the study of reliability: of a tiny run, and made up for every world."""

from collections.abc import Callable
from functools import cache

import pytest

from open_evaluation.intervals import Interval
from open_evaluation.simulations import reliability_study as study
from open_evaluation.simulations.labels import LABELS, MATCHES
from open_evaluation.simulations.reliability_study import (
    FALL,
    GAIN,
    OVERALL,
    STATED,
    WORLDS,
    BinRow,
    EstablishedRow,
    Finding,
    GainRow,
    LeanRow,
    LossRow,
    Mappings,
    MovedRow,
    ReachRow,
    ReliabilityResults,
    ShownRow,
    StatedRow,
    StepRow,
    judge,
    run_reliability,
)
from open_evaluation.simulations.study import StudySizes

SMALL_SEED = 7
SMALL_SIZES = StudySizes(tuning=1, test=2, nights=10)
FEW_SCENARIOS = tuple(
    world for world in WORLDS if world.name in ("steady", "improvers", "closed group", "fabricated")
)
FEW_OTHERS = WORLDS[-1:]
NAMES = [label.name for label in LABELS]


@cache
def small_reliability() -> ReliabilityResults:
    """A run in this process, on a few of the worlds."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(study, "SCENARIOS", FEW_SCENARIOS)
        patch.setattr(study, "OTHER_ASSUMPTIONS", FEW_OTHERS)
        return run_reliability(SMALL_SEED, SMALL_SIZES, 1)


def finding(estimate: float, half: float) -> Finding:
    """The corrected interval is wider than the plain one."""
    plain = Interval(estimate, estimate - half / 2, estimate + half / 2)
    return Finding(400, plain, Interval(estimate, estimate - half, estimate + half))


ABOVE = finding(0.3, 0.1)
BELOW = finding(-0.3, 0.1)
WITHIN = finding(0.0001, 0.0002)
OPEN = finding(0.3, 0.4)
FEW = Finding(49, None, None)


def made_up(
    *,
    step: Callable[[StepRow], Finding] = lambda row: WITHIN,
    stated: Callable[[StatedRow], Finding] = lambda row: WITHIN,
    gain: Callable[[GainRow], Finding] = lambda row: WITHIN,
    picks: dict[str, str] | None = None,
    median: Callable[[ReachRow], float | None] = lambda row: 7.5,
    value: float | None = 0.25,
) -> ReliabilityResults:
    """Results for every world, with a value of your choice for each number of a kind."""
    cells = study.cells(WORLDS)

    def line(start: float) -> tuple[float, ...]:
        """A mapping of its own for each start."""
        return tuple(start - knot / 250 for knot in range(101))

    def judged(row, choose, words):
        found = choose(row)
        return type(row)(**{**vars(row), "finding": found, "verdict": judge(found, words)})

    bins = range(len(study.BIN_STARTS))
    steps = [judged(StepRow(w, k, at, FEW, ""), step, FALL) for w, k in cells for at in bins[:-1]]
    states = [
        judged(StatedRow(w, k, mapping, at, FEW, ""), stated, STATED)
        for w, k in cells
        for mapping in study.MAPPINGS
        for at in bins
    ]
    gains = [
        judged(GainRow(w, k, label, against, FEW, ""), gain, GAIN)
        for w, k in [*cells, (OVERALL, study.EVERYONE)]
        for label, against in study.CONTRASTS
    ]
    reached = []
    for world in WORLDS:
        for label in NAMES:
            for target in study.TARGETS if label != MATCHES else ():
                row = ReachRow(world.name, label, target, None, 0.875)
                reached.append(ReachRow(world.name, label, target, median(row), 0.875))
    default = {
        name: next(label.name for label in LABELS if label.candidate == name)
        for name in study.CANDIDATES
    }
    return ReliabilityResults(
        steps=steps,
        stated=states,
        gains=gains,
        losses=[LossRow(w, k, n, value) for w, k in cells for n in NAMES],
        bins=[
            BinRow(w, k, at, *((0, 0) if value is None else (900, 400)), value, value, value)
            for w, k in cells
            for at in bins
        ],
        shown=[ShownRow(w, k, 900, value, value, value, value) for w, k in cells],
        reached=reached,
        established=[
            EstablishedRow(w, k, n, value, value) for w, k in cells for n in NAMES if n != MATCHES
        ],
        leans=[LeanRow(w, k, 0 if value is None else 1234, value) for w, k in cells],
        moved=[
            MovedRow(world.name, night, name, Interval(-2.0, -3.0, -1.0))
            for world in WORLDS
            for night in study.CHECKPOINTS.get(world.event, ())
            for name in NAMES
        ],
        seed=SMALL_SEED,
        sizes=study.SIZES,
        scenarios=tuple(world.name for world in study.SCENARIOS),
        others=tuple(world.name for world in study.OTHER_ASSUMPTIONS),
        compared=study.comparisons_in(WORLDS),
        mappings=Mappings(
            {world.name: line(0.5 + at / 100) for at, world in enumerate(WORLDS)},
            tuple(line(0.8 + at / 100) for at in range(len(LABELS))),
        ),
        tuning_losses=(0.05,) * len(LABELS),
        picks=default | (picks or {}),
    )
