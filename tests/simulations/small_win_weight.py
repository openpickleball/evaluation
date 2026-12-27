# SPDX-License-Identifier: AGPL-3.0-or-later
"""Results of the study of win_weight and bridges: of a tiny run, and made up for every world."""

from collections.abc import Callable
from dataclasses import replace
from functools import cache
from itertools import count

import pytest

from open_evaluation.intervals import Interval
from open_evaluation.simulations import win_weight_study as study
from open_evaluation.simulations.pool_leagues import LinkWorld, Meeting, Place, Season, Way
from open_evaluation.simulations.study import verdict
from open_evaluation.simulations.win_weight_study import (
    ClampRow,
    ContrastRow,
    CurveRow,
    ExtraRow,
    Fit,
    FlagRow,
    LinkRow,
    Part,
    RecoverRow,
    ScoreRow,
    Sizes,
    WinWeightResults,
    measures_of,
    run_win_weight,
)

SMALL_SEED = 7
SMALL_SIZES = Sizes(tuning=1, test=2, season=Season(nights=11, event=6, thrown=2))


def only(part: Part, *names: str) -> Part:
    found = tuple(world for world in part.worlds if world.name in names)
    assert len(found) == len(names)
    return replace(part, worlds=found)


# The other part has a world of that name too, and the checks look worlds up by name.
CHANGING_POOLS = LinkWorld("changing pools", step_sd=0.05)
_BRIDGES = only(study.BRIDGES, "three a night", "loose pool", "fed wins")
FEW_PARTS = (
    only(study.WIN_WEIGHT, "as league", "changing skill", "closing skill"),
    replace(_BRIDGES, worlds=(*_BRIDGES.worlds, CHANGING_POOLS)),
)


@cache
def small_win_weight() -> WinWeightResults:
    """A run in this process."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(study, "PARTS", FEW_PARTS)
        return run_win_weight(SMALL_SEED, SMALL_SIZES, 1)


def interval(estimate: float, half: float) -> Interval:
    return Interval(estimate, estimate - half, estimate + half)


ABOVE = interval(0.3, 0.1)
BELOW = interval(-0.3, 0.1)
WITHIN = interval(0.0, 0.0001)
OPEN = interval(0.3, 0.4)

INFORMATION = (
    study.BIAS,
    *(study.partners_loss(way) for way in Way),
    *(study.points_drop(way) for way in Way),
)


def made_up(
    contrast: Callable[[ContrastRow], Interval] = lambda row: WITHIN,
    *,
    fit: Callable[[Fit], Fit] = lambda row: row,
    score: Callable[[ScoreRow], float] | None = None,
    median: float | None = 7.5,
    never: float = 0.125,
    parts: tuple[Part, ...] = study.PARTS,
) -> WinWeightResults:
    """Results for every world. Every number differs from every other one of its kind."""
    steps = count(1)

    def scored(row: ScoreRow) -> ScoreRow:
        return replace(row, score=0.0113 * next(steps) if score is None else score(row))

    found = WinWeightResults(
        seed=SMALL_SEED, sizes=study.SIZES, parts=parts, compared=study.comparisons_in(parts)
    )
    for part in parts:
        for at, world in enumerate(part.worlds):
            blank = Interval(0.0, 0.0, 0.0)
            for name, against in part.contrasts:
                for measure in measures_of(world):
                    row = ContrastRow(
                        part.name, world.name, name, against, measure.name, 400, blank, blank, ""
                    )
                    own = contrast(row)
                    narrow = interval(own.estimate, (own.high - own.low) / 4)
                    found.contrasts.append(
                        replace(
                            row,
                            interval=narrow,
                            corrected=own,
                            verdict=verdict(own, measure.bar),
                        )
                    )
            judged = [measure.name for measure in measures_of(world)]
            throwing = not isinstance(world, LinkWorld)
            names = dict.fromkeys(judged)
            if throwing:
                names |= dict.fromkeys(measure.name for measure in study.HONEST_MEASURES)
                names |= dict.fromkeys(INFORMATION)
            for place, setting in enumerate(part.settings):
                where = (part.name, world.name, setting.name)
                found.scores.extend(
                    scored(ScoreRow(*where, name, name in judged, 0.0)) for name in names
                )
                spread = 0.5 + 0.1 * at + 0.01 * place
                found.clamped.append(ClampRow(*where, (100 * at + 10 * place + 1) / 1100))
                if study.needs_fit(world):
                    a = study.A_GRID[10 * at + place + 1]
                    found.fits.append(fit(Fit(*where, a, False, spread, True)))
                if throwing:
                    found.recovered.extend(
                        RecoverRow(
                            world.name,
                            setting.name,
                            way,
                            None if median is None else median + 100 * at + 3 * place + k,
                            never,
                        )
                        for k, way in enumerate(Way)
                    )
                    found.curves.extend(
                        CurveRow(*where, way, tuple(spread + k + m / 100 for m in range(60)))
                        for k, way in enumerate(Way)
                    )
                    continue
                found.extra.append(
                    ExtraRow(
                        world.name,
                        setting.name,
                        across=100 * at + 1.0037 * place,
                        inside=0.0011 * (10 * at + place),
                        owed=0.0125 * (10 * at + place),
                    )
                )
                if world.meeting is Meeting.LINKED:
                    means = tuple(spread - night / 100 for night in range(20))
                    found.curves.append(CurveRow(*where, None, means))
            if not throwing:
                found.flagged.extend(
                    FlagRow(world.name, first, first + 4, own, 1000, 100 * at + 10 * k + first)
                    for first in range(1, 41, 5)
                    for k, own in enumerate((Place.ACROSS, Place.INSIDE))
                )
                if world.meeting is Meeting.LINKED:
                    found.links.append(LinkRow(world.name, 0.1 * at, 10.0 * at, 0.05 * at))
    return found


def distinct() -> Callable[[ContrastRow], Interval]:
    """Another estimate for every comparison, also after rounding, and every verdict."""
    steps = count(1)

    def choose(row: ContrastRow) -> Interval:
        at = next(steps)
        size = 0.0137 * at * (-1 if at % 3 == 0 else 1)
        return interval(size, abs(size) * (2 if at % 5 == 0 else 0.5))

    return choose
