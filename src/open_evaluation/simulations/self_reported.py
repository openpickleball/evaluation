# SPDX-License-Identifier: AGPL-3.0-or-later
"""The study of the weight of self-reported matches and of their repeat limit (issue #19).

The seed, the sizes, the worlds and the settings were fixed before any result was seen, in
docs/plans/2026-12-26-issue-19-self-reported-study.md.
"""

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from functools import partial

from open_engine import Config, MatchType, RejectionReason

from .gaming import CollusionRun, GamingSizes, collusion_leagues, rate_collusion
from .noisy_league import (
    EVERYONE,
    INSIDE,
    OUTSIDERS,
    SELF_REPORTED_SHARE,
    Assumption,
    Population,
    fixed_pairs,
    foursome,
    play_noisy,
)
from .rating import V1, Variant
from .study import (
    BASES,
    PLAYED,
    Part,
    Setting,
    SimulatedLeague,
    StudyResults,
    StudySizes,
    World,
    run_study,
)
from .suite import in_processes
from .summary import Band, bands

NAME = "self-reported"
SEED = 20261226
COST_SEED = 0  # that of the published padding scenario
NO_MAXIMUM = 1_000_000

WEIGHTS = "weights"  # the parts
REPEATS = "repeats"
PRESENT = "present"
CONTROLLED = (0.20, 0.60, 0.90)  # the weights that have a control


@dataclass(frozen=True)
class SelfReportedSizes:
    study: StudySizes = field(default_factory=lambda: StudySizes(tuning=50, test=200, nights=26))
    cost_replicates: int = 20
    cost: GamingSizes = field(default_factory=GamingSizes)

    def __post_init__(self) -> None:
        if self.cost_replicates < 1:
            raise ValueError("cost_replicates must be at least 1")


SIZES = SelfReportedSizes()


# Settings. Each changes only the fields that its function names.


def _unchanged(cfg: Config) -> Config:
    return cfg


def _with_weight(cfg: Config, weight: float) -> Config:
    return replace(cfg, match_weights={**cfg.match_weights, MatchType.SELF_REPORTED: weight})


def _with_all_weights(cfg: Config, as_at: float) -> Config:
    """All weights times one factor, for the mean match weight of another self-reported one."""
    weights = cfg.match_weights
    factor = _mean_weight(cfg, as_at) / _mean_weight(cfg, weights[MatchType.SELF_REPORTED])
    return replace(cfg, match_weights={kind: w * factor for kind, w in weights.items()})


def _mean_weight(cfg: Config, self_reported: float) -> float:
    league = cfg.match_weights[MatchType.LEAGUE]
    return SELF_REPORTED_SHARE * self_reported + (1 - SELF_REPORTED_SHARE) * league


def _with_limit(
    cfg: Config, factor: float, most: int = NO_MAXIMUM, days: int = 90, weight: float = 0.40
) -> Config:
    return replace(
        _with_weight(cfg, weight),
        self_reported_repeat_factor=factor,
        self_reported_max_repeats=most,
        self_reported_repeat_window_days=days,
    )


def weight_name(weight: float) -> str:
    return f"weight {weight:.2f}"


def control_name(weight: float) -> str:
    return f"all weights as at {weight:.2f}"


def _weight(weight: float) -> Setting:
    return Setting(weight_name(weight), partial(_with_weight, weight=weight))


_PRESENT = Setting(PRESENT, _unchanged)
_OFF = Setting("limit off", partial(_with_limit, factor=1.0))

WEIGHT_SETTINGS = (
    _PRESENT,
    *(_weight(weight) for weight in (0.10, 0.20, 0.30, 0.50, 0.60, 0.75, 0.90, 1.00)),
    *(
        Setting(control_name(weight), partial(_with_all_weights, as_at=weight))
        for weight in CONTROLLED
    ),
    _OFF,
)
REPEAT_SETTINGS = (
    _PRESENT,
    Setting("factor 1", partial(_with_limit, factor=1.0, most=4)),
    Setting("factor 1, at most 8", partial(_with_limit, factor=1.0, most=8)),
    Setting("factor 0.75, no maximum", partial(_with_limit, factor=0.75)),
    Setting("factor 0.5, no maximum", partial(_with_limit, factor=0.5)),
    Setting("at most 2", partial(_with_limit, factor=0.5, most=2)),
    Setting("window 30 days", partial(_with_limit, factor=0.5, most=4, days=30)),
    _OFF,
    *(
        Setting(
            f"limit off, {weight_name(weight)}", partial(_with_limit, factor=1.0, weight=weight)
        )
        for weight in (0.10, 0.20, 0.60, 0.90)
    ),
    _weight(0.20),
    _weight(0.90),
)
# Both parts, with each setting once.
SETTINGS = {setting.name: setting for setting in (*WEIGHT_SETTINGS, *REPEAT_SETTINGS)}


# Worlds

_STEP_SD = 0.05
_POOL = Population("everybody", 32)
_WEIGHT_ASSUMPTIONS = (
    Assumption("as league"),
    Assumption("noise x1.5", self_reported_sd=0.9),
    Assumption("noise x2", self_reported_sd=1.2),
    Assumption("noise x3", self_reported_sd=1.8),
    Assumption("wrong scores", wrong_share=0.10),
    Assumption("one-sided", winners_only=8),
    Assumption("fabricated", fabricators=4),
)
_POPULATIONS = (
    Population("foursome", 24, 4, foursome, exhibitions=12),
    Population("foursome, no outside play", 24, 4, foursome, joins=False, exhibitions=12),
    Population("fixed pairs", 24, 8, fixed_pairs, paired=True, exhibitions=12),
    Population("eight rotating", 24, 8, exhibitions=12),
    Population("mixed pool", 32, exhibitions=12),
)
_REPEAT_ASSUMPTIONS = (
    Assumption("steady"),
    Assumption("changing skill", step_sd=_STEP_SD),
    Assumption("noisier", self_reported_sd=1.2),
    Assumption("lasting edge", edge_sd=0.3),
)


def _weight_world(assumption: Assumption, skill: str) -> World:
    return World(
        f"{assumption.name}: {skill}",
        (PLAYED,),
        partial(
            play_noisy, scenario="self-reported-weights", population=_POOL, assumption=assumption
        ),
    )


def _repeat_world(population: Population, assumption: Assumption) -> World:
    return World(
        f"{population.name}: {assumption.name}",
        (INSIDE, OUTSIDERS) if population.group else (EVERYONE,),
        partial(
            play_noisy,
            scenario="self-reported-repeats",
            population=population,
            assumption=assumption,
        ),
    )


# What is kept of each test league: how noisy its entries are, and how often the limit applies

_NOISE_SUMS = 4


def entry_noise(league: SimulatedLeague) -> tuple[float, ...]:
    """Sums over the entered matches, of the self-reported ones and then of the others.

    Each is the squared difference between the entered point share and the one that true
    skill gives, with the number of matches after it.
    """
    found = []
    for self_reported in (True, False):
        squares = []
        for moment in league.moments:
            match = moment.entered
            if match is None:
                continue
            if (match.match_type is MatchType.SELF_REPORTED) == self_reported:
                points_a = sum(a for a, _ in match.games)
                points = sum(a + b for a, b in match.games)
                squares.append((points_a / points - moment.true_share) ** 2)
        found += [math.fsum(squares), float(len(squares))]
    return tuple(found)


def noise_ratio(looks: Sequence[tuple[float, ...]]) -> float | None:
    """The mean squared difference of self-reported matches, divided by that of the others."""
    noise = [look[:_NOISE_SUMS] for look in looks]
    own, own_count, others, others_count = (math.fsum(sums) for sums in zip(*noise, strict=True))
    if not own_count or not others:
        return None
    return (own / own_count) / (others / others_count)


def limit_counts(league: SimulatedLeague) -> tuple[float, ...]:
    """What the present setting of v1 does with the self-reported matches, as the engine says.

    How many are entered, declined for the repeat limit, and counted at a reduced weight. The
    same three follow for the matches of a group among itself.
    """
    live = V1.start()
    # Each match is a single game to 11, so nothing but a repeat changes its weight.
    full = V1.cfg.match_weights[MatchType.SELF_REPORTED]
    group = set(league.group)
    every, own = [0.0] * 3, [0.0] * 3
    for moment in league.moments:
        if moment.entered is None:
            continue
        result = live.record(moment.entered)
        if moment.entered.match_type is not MatchType.SELF_REPORTED:
            continue
        declined = result.reason is RejectionReason.SELF_REPORTED_REPEAT_LIMIT
        reduced = result.counted and result.effective_weight < full
        inside = bool(group) and group >= {*moment.team_a, *moment.team_b}
        for counts in (every, own) if inside else (every,):
            for at, holds in enumerate((True, declined, reduced)):
                counts[at] += holds
    return (*every, *own)


@dataclass(frozen=True)
class LimitShares:
    """Of the entered self-reported matches, the shares that the present limit changes."""

    declined: float | None
    reduced: float | None  # counted, at a reduced weight
    group_declined: float | None  # of the matches of a group among itself
    group_reduced: float | None

    @property
    def changed(self) -> float | None:
        """The share that the limit changes, of the group's own matches if there is a group."""
        declined, reduced = self.declined, self.reduced
        if self.group_declined is not None:
            declined, reduced = self.group_declined, self.group_reduced
        return None if declined is None or reduced is None else declined + reduced


def limit_shares(looks: Sequence[tuple[float, ...]]) -> LimitShares:
    """The shares over the matches of all leagues."""
    counts = [look[_NOISE_SUMS:] for look in looks]
    entered, declined, reduced, own, own_declined, own_reduced = (
        math.fsum(sums) for sums in zip(*counts, strict=True)
    )
    return LimitShares(
        declined / entered if entered else None,
        reduced / entered if entered else None,
        own_declined / own if own else None,
        own_reduced / own if own else None,
    )


def look_at(league: SimulatedLeague) -> tuple[float, ...]:
    return (*entry_noise(league), *limit_counts(league))


PARTS = (
    Part(
        WEIGHTS,
        tuple(
            _weight_world(replace(assumption, step_sd=step), skill)
            for assumption in _WEIGHT_ASSUMPTIONS
            for skill, step in (("fixed skill", 0.0), ("changing skill", _STEP_SD))
        ),
        WEIGHT_SETTINGS,
        look_at,
    ),
    Part(
        REPEATS,
        tuple(
            _repeat_world(population, assumption)
            for population in _POPULATIONS
            for assumption in _REPEAT_ASSUMPTIONS
        ),
        REPEAT_SETTINGS,
        look_at,
    ),
)


# The cost side: what fabricated matches gain in an established league


@dataclass(frozen=True)
class CostRow:
    base: str
    setting: str
    fabricated: int
    counted_share: float
    target_gain: Band
    others_change: Band


@dataclass(frozen=True)
class _CostTask:
    settings: tuple[Setting, ...]
    replicate: int
    sizes: GamingSizes


def _cost_of(task: _CostTask) -> list[CollusionRun]:
    leagues, group = collusion_leagues(COST_SEED, task.replicate, task.sizes)
    return [
        rate_collusion(
            leagues[MatchType.SELF_REPORTED, count],
            group,
            task.sizes.collusion_established,
            Variant(setting.name, setting.change(base.cfg)),
        )
        for base in BASES
        for setting in task.settings
        for count in task.sizes.collusion_sizes
    ]


def cost_side(
    settings: tuple[Setting, ...], replicates: int, sizes: GamingSizes, jobs: int
) -> tuple[CostRow, ...]:
    """The self-reported arms of the padding scenario, under every setting and base."""
    tasks = [_CostTask(settings, replicate, sizes) for replicate in range(replicates)]
    found = zip(*in_processes(_cost_of, tasks, jobs), strict=True)
    return tuple(
        CostRow(
            base.name,
            setting.name,
            count,
            counted_share=statistics.fmean(run.counted_share for run in runs),
            **bands(runs, "target_gain", "others_change"),
        )
        for base in BASES
        for setting in settings
        for count in sizes.collusion_sizes
        for runs in [next(found)]
    )


@dataclass(frozen=True)
class SelfReportedResults:
    study: StudyResults
    sizes: SelfReportedSizes
    cost: tuple[CostRow, ...]


def run_self_reported(seed: int, sizes: SelfReportedSizes, jobs: int) -> SelfReportedResults:
    """The whole study. The number of jobs changes no result."""
    return SelfReportedResults(
        run_study(PARTS, seed, sizes.study, jobs),
        sizes,
        cost_side(tuple(SETTINGS.values()), sizes.cost_replicates, sizes.cost, jobs),
    )
