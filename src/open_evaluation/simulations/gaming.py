# SPDX-License-Identifier: AGPL-3.0-or-later
"""Scenarios on doubles teams of unequal players, and on players who game the ratings.

- Carrying: a weak and a strong player who are often or always partners.
- Lopsided: whether teams with a large gap between the partners score as predicted.
- Sandbagging: a player who loses on purpose for some nights and then plays honestly.
- Farming: a strong player who only meets weak ones.
- Padding: four players who record fabricated matches, and new players who only
  play among themselves.

Each runs under several variants of the engine, which all rate the same matches.
The arms of a scenario share the true skills, and their schedules and games start
from the same seeds. A replicate holds one entry for each variant, in their order.
"""

import random
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import groupby
from typing import NamedTuple

from open_engine import Match, MatchType, RejectionReason, expected_point_share

from .league import (
    MODELS,
    TRUTH_SCALE,
    League,
    Slot,
    Team,
    draw_round,
    draw_skills,
    names,
    pair_up,
    play,
    play_league,
    seeded,
    shuffled_night,
    slots,
    team_skill,
)
from .rating import PUBLISHED, Variant, errors, from_truth_units, to_truth_units
from .scenario import Scenario, check_sizes, require
from .summary import Band, WithinSummary, band, bands, some_band, summarize_within

ROUNDS = 3  # a night
PARTNER_GAP_FILTER = 1.0  # in truth units
GAP_EDGES = (0.5, 1.0)  # between the bins of the lopsided scenario, in truth units
CARRY_PAIR: Team = ("W", "S")
CARRY_SKILLS = (3.0, 4.6)
FIXED_PAIR: Team = ("P", "Q")
FIXED_SKILLS = (3.8, 3.8)
LOPSIDED_MEAN = 3.8
LOPSIDED_SD = 0.6
SANDBAGGER = "X"
SANDBAGGER_SKILL = 4.2
SANDBAG_MODES = ("soft", "hard")
SOFT_TANK = 1.0
RECOVERY_TOLERANCES = (0.25, 0.1)
FARMER = "F"
FARMER_SKILL = 4.6
FARM_ARMS = ("farming", "control")
COLLUSION_TYPES = (MatchType.LEAGUE, MatchType.SELF_REPORTED)
COLLUSION_GROUP = 4
CLOSED_SKILL = 3.0
ROUND_STRIDE = 100  # between the sequence numbers of two rounds of the closed group's league

type Variants = Sequence[Variant]


@dataclass(frozen=True)
class GamingSizes:
    """How large each scenario is. The defaults are the published sizes."""

    carry_background: int = 22
    carry_nights: int = 30
    carry_fractions: tuple[float, ...] = (0.0, 0.5, 1.0)
    lopsided_players: int = 32
    lopsided_nights: int = 30
    lopsided_burn_in: int = 10
    sandbag_background: int = 23
    sandbag_established: int = 20
    sandbag_tank: int = 5
    sandbag_after: int = 20
    farm_background: int = 32
    farm_weak: int = 11
    farm_established: int = 20
    farm_nights: int = 20
    collusion_background: int = 24
    collusion_established: int = 20
    collusion_sizes: tuple[int, ...] = (10, 20, 40)
    closed_league: int = 24
    closed_established: int = 20
    closed_nights: int = 20
    closed_sizes: tuple[int, ...] = (4, 8)

    def __post_init__(self) -> None:
        least = {
            "carry_fractions": 0,
            "lopsided_burn_in": 0,
            "sandbag_background": 3,  # one court with the sandbagger
            "farm_weak": 3,  # the farmer's partner and two opponents
            "collusion_background": COLLUSION_GROUP + 4,
        }
        check_sizes(self, least)
        ends = min(self.carry_fractions) == 0 and max(self.carry_fractions) == 1
        rule = "run from 0, to compare with, to 1, for the filter"
        require(ends, "carry_fractions", rule)
        # The report says that these players fill the courts.
        pair = len(CARRY_PAIR)
        rule = f"be {pair} less than a multiple of 4"
        require((self.carry_background + pair) % 4 == 0, "carry_background", rule)
        for name in (
            "lopsided_players",
            "farm_background",
            "collusion_background",
            "closed_league",
        ):
            require(getattr(self, name) % 4 == 0, name, "be a multiple of 4")
        whole = all(size % 4 == 0 for size in self.closed_sizes)
        require(whole, "closed_sizes", "hold multiples of 4")
        burned = self.lopsided_burn_in < self.lopsided_nights
        require(burned, "lopsided_burn_in", "be below lopsided_nights")
        enough = self.farm_weak <= self.farm_background
        require(enough, "farm_weak", "be at most farm_background")


def _two_seeds(rng: random.Random) -> tuple[int, int]:
    """The seeds from which every arm starts its schedule and its games."""
    return rng.getrandbits(64), rng.getrandbits(64)


def _filtered(variant: Variant) -> Variant:
    """The variant with the partner-gap filter on."""
    gap = from_truth_units(PARTNER_GAP_FILTER, variant.cfg)
    return replace(variant, cfg=replace(variant.cfg, max_doubles_partner_gap=gap))


# Carrying


@dataclass(frozen=True)
class CarryRow:
    config: str
    model: str
    fraction: float
    w_error: Band
    s_error: Band
    w_effect: Band  # the error minus the one at fraction 0 in the same replicate
    s_effect: Band
    w_reliability: Band


@dataclass(frozen=True)
class CarryCurveRow:
    config: str
    model: str
    fraction: float
    night: int
    w_error: Band
    s_error: Band


@dataclass(frozen=True)
class PairRow:
    config: str
    model: str
    p_error: Band
    q_error: Band
    pair_error: Band


@dataclass(frozen=True)
class CarryFilterRow:
    config: str
    rejected: Band  # the share of the matches
    w_error: Band
    w_error_without: Band


@dataclass(frozen=True)
class Carrying:
    rows: tuple[CarryRow, ...]
    curve: tuple[CarryCurveRow, ...]
    pairs: tuple[PairRow, ...]
    filtered: tuple[CarryFilterRow, ...]
    nights: int


class CarryArm(NamedTuple):
    pair: Team
    fraction: float  # of the rounds in which the pair are partners
    model: str


@dataclass(frozen=True)
class CarryRun:
    """The errors of the pair's two players after every night."""

    first: tuple[float, ...]
    second: tuple[float, ...]
    reliability: float  # of the first player, at the end
    rejected: float


@dataclass(frozen=True)
class CarryRuns:
    by_arm: dict[CarryArm, CarryRun]
    filtered: CarryRun


_ALWAYS_CARRIED = CarryArm(CARRY_PAIR, 1.0, "mean")


def carrying_schedule(
    rng: random.Random, background: Sequence[str], pair: Team, fraction: float, *, nights: int
) -> list[list[Slot]]:
    """Everyone plays every round. A chance of fraction makes the pair partners in a round."""
    everyone = [*background, *pair]
    courts = len(everyone) // 4
    schedule = []
    for _ in range(nights):
        night: list[Slot] = []
        for number in range(ROUNDS):
            if rng.random() < fraction:
                first, second = rng.sample(background, 2)
                rest = [player for player in background if player not in (first, second)]
                rng.shuffle(rest)
                pairings = [(pair, (first, second)), *pair_up(rest)]
            else:
                pairings = draw_round(rng, everyone, courts)
            night += slots(pairings, number * courts)
        schedule.append(night)
    return schedule


def carrying_leagues(seed: int, replicate: int, sizes: GamingSizes) -> dict[CarryArm, League]:
    rng = seeded(seed, "carrying", replicate)
    background = names("B", sizes.carry_background)
    base = draw_skills(rng, background)
    schedule_seed, game_seed = _two_seeds(rng)
    arms = [(CARRY_PAIR, CARRY_SKILLS, fraction) for fraction in sizes.carry_fractions]
    leagues = {}
    for pair, pair_skills, fraction in [*arms, (FIXED_PAIR, FIXED_SKILLS, 1.0)]:
        skill = base | dict(zip(pair, pair_skills, strict=True))
        schedule = carrying_schedule(
            random.Random(schedule_seed), background, pair, fraction, nights=sizes.carry_nights
        )
        for model in MODELS:
            league = play_league(random.Random(game_seed), schedule, skill, model)
            leagues[CarryArm(pair, fraction, model)] = league
    return leagues


def _rate_carrying(league: League, pair: Team, variant: Variant) -> CarryRun:
    live = variant.start()
    by_night = []
    results = []
    for night in league.nights:
        results += [live.record(match) for match in night]
        by_night.append(errors(live, league.skill, league.skill))
    first, second = pair
    return CarryRun(
        first=tuple(found[first] for found in by_night),
        second=tuple(found[second] for found in by_night),
        reliability=live.reliability(first, league.last_day),
        rejected=statistics.fmean(
            result.reason is RejectionReason.DOUBLES_PARTNER_GAP for result in results
        ),
    )


def replicate_carrying(
    seed: int, replicate: int, sizes: GamingSizes, variants: Variants
) -> tuple[CarryRuns, ...]:
    leagues = carrying_leagues(seed, replicate, sizes)
    return tuple(
        CarryRuns(
            by_arm={
                arm: _rate_carrying(league, arm.pair, variant) for arm, league in leagues.items()
            },
            filtered=_rate_carrying(leagues[_ALWAYS_CARRIED], CARRY_PAIR, _filtered(variant)),
        )
        for variant in variants
    )


def summarize_carrying(
    replicates: Sequence[tuple[CarryRuns, ...]], sizes: GamingSizes, variants: Variants
) -> Carrying:
    rows = []
    curve = []
    pairs = []
    filtered = []
    for variant, runs in zip(variants, zip(*replicates, strict=True), strict=True):
        for model in MODELS:
            zero = [run.by_arm[CarryArm(CARRY_PAIR, 0.0, model)] for run in runs]
            for fraction in sizes.carry_fractions:
                arm = [run.by_arm[CarryArm(CARRY_PAIR, fraction, model)] for run in runs]
                rows.append(
                    CarryRow(
                        config=variant.name,
                        model=model,
                        fraction=fraction,
                        w_error=band([run.first[-1] for run in arm]),
                        s_error=band([run.second[-1] for run in arm]),
                        w_effect=band(
                            [run.first[-1] - z.first[-1] for run, z in zip(arm, zero, strict=True)]
                        ),
                        s_effect=band(
                            [
                                run.second[-1] - z.second[-1]
                                for run, z in zip(arm, zero, strict=True)
                            ]
                        ),
                        w_reliability=band([run.reliability for run in arm]),
                    )
                )
                curve += [
                    CarryCurveRow(
                        config=variant.name,
                        model=model,
                        fraction=fraction,
                        night=night + 1,
                        w_error=band([run.first[night] for run in arm]),
                        s_error=band([run.second[night] for run in arm]),
                    )
                    for night in range(sizes.carry_nights)
                ]
            fixed = [run.by_arm[CarryArm(FIXED_PAIR, 1.0, model)] for run in runs]
            pairs.append(
                PairRow(
                    config=variant.name,
                    model=model,
                    p_error=band([run.first[-1] for run in fixed]),
                    q_error=band([run.second[-1] for run in fixed]),
                    pair_error=band([(run.first[-1] + run.second[-1]) / 2 for run in fixed]),
                )
            )
        filtered.append(
            CarryFilterRow(
                config=variant.name,
                rejected=band([run.filtered.rejected for run in runs]),
                w_error=band([run.filtered.first[-1] for run in runs]),
                w_error_without=band([run.by_arm[_ALWAYS_CARRIED].first[-1] for run in runs]),
            )
        )
    return Carrying(tuple(rows), tuple(curve), tuple(pairs), tuple(filtered), sizes.carry_nights)


# Lopsided against balanced teams


@dataclass(frozen=True)
class LopsidedRow:
    config: str
    model: str
    filtered: bool
    bin: int
    matches: int  # over all replicates
    residual: Band | None  # of each replicate's mean residual in the bin


@dataclass(frozen=True)
class LopsidedFilterRow:
    config: str
    model: str
    rejected: Band


@dataclass(frozen=True)
class AnalyticRow:
    """4.5 + 2.5 against 3.5 + 3.5: the lopsided team's share of the points."""

    model: str
    true_share: float
    engine_share: float  # the prediction from correct ratings


@dataclass(frozen=True)
class Lopsided:
    rows: tuple[LopsidedRow, ...]
    filtered: tuple[LopsidedFilterRow, ...]
    analytic: tuple[AnalyticRow, ...]
    nights: int
    burn_in: int


@dataclass(frozen=True)
class LopsidedRun:
    counts: tuple[int, ...]  # of matches in each bin
    means: tuple[float | None, ...]  # of their residuals
    rejected: float


def gap_bin(difference: float) -> int:
    return sum(difference >= edge for edge in GAP_EDGES)


def lopsided_analytic() -> tuple[AnalyticRow, ...]:
    return tuple(
        AnalyticRow(
            model=model,
            true_share=expected_point_share(team_skill(4.5, 2.5, model), 3.5, TRUTH_SCALE),
            engine_share=expected_point_share(3.5, 3.5, TRUTH_SCALE),
        )
        for model in MODELS
    )


def lopsided_residual(
    match: Match, skill: Mapping[str, float], predicted_a: float
) -> tuple[float, float]:
    """How much larger one team's gap in true skill is, and that team's residual.

    The residual is its actual minus its predicted share of the points. With equal
    gaps it is team A's.
    """
    gap_a, gap_b = (
        abs(skill[first] - skill[second]) for first, second in (match.team_a, match.team_b)
    )
    points_a, points_b = (sum(points) for points in zip(*match.games, strict=True))
    residual_a = points_a / (points_a + points_b) - predicted_a
    return abs(gap_a - gap_b), residual_a if gap_a >= gap_b else -residual_a


def lopsided_leagues(seed: int, replicate: int, sizes: GamingSizes) -> dict[str, League]:
    """One league for each truth model, with everyone in every round."""
    rng = seeded(seed, "lopsided", replicate)
    players = names("L", sizes.lopsided_players)
    skill = draw_skills(rng, players, LOPSIDED_MEAN, LOPSIDED_SD)
    schedule_seed, game_seed = _two_seeds(rng)
    schedule_rng = random.Random(schedule_seed)
    schedule = [shuffled_night(schedule_rng, players, ROUNDS) for _ in range(sizes.lopsided_nights)]
    return {
        model: play_league(random.Random(game_seed), schedule, skill, model) for model in MODELS
    }


def _rate_lopsided(league: League, burn_in: int, variant: Variant) -> LopsidedRun:
    live = variant.start()
    residuals: list[list[float]] = [[] for _ in range(len(GAP_EDGES) + 1)]
    results = []
    for number, night in enumerate(league.nights):
        for match in night:
            team_a, team_b = (
                statistics.fmean(live.truth_rating(player) for player in team)
                for team in (match.team_a, match.team_b)
            )
            result = live.record(match)
            results.append(result)
            if number >= burn_in and result.counted:
                predicted = expected_point_share(team_a, team_b, TRUTH_SCALE)
                gap, residual = lopsided_residual(match, league.skill, predicted)
                residuals[gap_bin(gap)].append(residual)
    return LopsidedRun(
        counts=tuple(len(values) for values in residuals),
        means=tuple(statistics.fmean(values) if values else None for values in residuals),
        rejected=statistics.fmean(
            result.reason is RejectionReason.DOUBLES_PARTNER_GAP for result in results
        ),
    )


def replicate_lopsided(
    seed: int, replicate: int, sizes: GamingSizes, variants: Variants
) -> tuple[dict[tuple[str, bool], LopsidedRun], ...]:
    """The runs of each variant, by truth model and by whether the filter is on."""
    leagues = lopsided_leagues(seed, replicate, sizes)
    return tuple(
        {
            (model, filtered): _rate_lopsided(
                league, sizes.lopsided_burn_in, _filtered(variant) if filtered else variant
            )
            for model, league in leagues.items()
            for filtered in (False, True)
        }
        for variant in variants
    )


def summarize_lopsided(
    replicates: Sequence[tuple[dict[tuple[str, bool], LopsidedRun], ...]],
    sizes: GamingSizes,
    variants: Variants,
) -> Lopsided:
    rows = []
    rejected = []
    for variant, runs in zip(variants, zip(*replicates, strict=True), strict=True):
        for model in MODELS:
            for filtered in (False, True):
                arm = [run[model, filtered] for run in runs]
                for index in range(len(GAP_EDGES) + 1):
                    means = [run.means[index] for run in arm]
                    rows.append(
                        LopsidedRow(
                            config=variant.name,
                            model=model,
                            filtered=filtered,
                            bin=index,
                            matches=sum(run.counts[index] for run in arm),
                            residual=some_band([mean for mean in means if mean is not None]),
                        )
                    )
            shares = [run[model, True].rejected for run in runs]
            rejected.append(LopsidedFilterRow(variant.name, model, band(shares)))
    return Lopsided(
        rows=tuple(rows),
        filtered=tuple(rejected),
        analytic=lopsided_analytic(),
        nights=sizes.lopsided_nights,
        burn_in=sizes.lopsided_burn_in,
    )


# Sandbagging


@dataclass(frozen=True)
class SandbagRow:
    config: str
    mode: str
    before: Band  # the error of X after the established nights
    lowest: Band
    drop: Band  # from before to lowest
    drop_per_match: Band
    within: tuple[WithinSummary, ...]  # matches after the tank until back at before
    end: Band
    rd_before: Band
    rd_after_tank: Band
    rd_end: Band
    reliability_before: Band
    reliability_end: Band


@dataclass(frozen=True)
class SandbagCurveRow:
    config: str
    mode: str
    x_match: int
    error: Band


@dataclass(frozen=True)
class Sandbagging:
    rows: tuple[SandbagRow, ...]
    curve: tuple[SandbagCurveRow, ...]
    established_matches: int
    tank_matches: int
    after_matches: int


@dataclass(frozen=True)
class SandbagRun:
    """What the engine says about X."""

    errors: tuple[float, ...]  # after each round, in which X plays one match
    rd_before: float
    rd_after_tank: float
    rd_end: float
    reliability_before: float
    reliability_end: float


def _lose_to_nil(slot: Slot, player: str) -> Slot:
    if player not in slot.players:
        return slot
    return replace(slot, games=((0, 11),) if player in slot.team_a else ((11, 0),))


def sandbag_leagues(seed: int, replicate: int, sizes: GamingSizes) -> dict[str, League]:
    """One league for each way to tank. X plays every round.

    In the tank nights X plays below true skill (soft) or loses every game 0-11 (hard).
    """
    rng = seeded(seed, "sandbagging", replicate)
    background = names("B", sizes.sandbag_background)
    skill = draw_skills(rng, background) | {SANDBAGGER: SANDBAGGER_SKILL}
    schedule_seed, game_seed = _two_seeds(rng)
    schedule_rng = random.Random(schedule_seed)
    before_tank = sizes.sandbag_established
    after_tank = before_tank + sizes.sandbag_tank
    schedule = [
        shuffled_night(schedule_rng, list(skill), ROUNDS, must_play=frozenset({SANDBAGGER}))
        for _ in range(after_tank + sizes.sandbag_after)
    ]
    leagues = {}
    for mode in SANDBAG_MODES:
        game_rng = random.Random(game_seed)
        nights = []
        for number, night in enumerate(schedule):
            tonight = skill
            if before_tank <= number < after_tank:
                if mode == "soft":
                    tonight = skill | {SANDBAGGER: SANDBAGGER_SKILL - SOFT_TANK}
                else:
                    night = [_lose_to_nil(slot, SANDBAGGER) for slot in night]
            nights.append(tuple(play(game_rng, night, tonight, number)))
        leagues[mode] = League(tuple(nights), skill, active=(tuple(skill),) * len(nights))
    return leagues


def _rate_sandbagging(league: League, sizes: GamingSizes, variant: Variant) -> SandbagRun:
    live = variant.start()
    courts = len(league.skill) // 4
    by_round = []
    rd = []
    reliability = []
    for night in league.nights:
        for _, round_ in groupby(night, key=lambda match: match.sequence // courts):
            for match in round_:
                live.record(match)
            by_round.append(errors(live, league.skill, league.skill)[SANDBAGGER])
        state = live.state(SANDBAGGER)
        rd.append(variant.cfg.new_player_rd if state is None else state.rd)
        reliability.append(live.reliability(SANDBAGGER, night[0].played_on))
    last_established = sizes.sandbag_established - 1
    return SandbagRun(
        errors=tuple(by_round),
        rd_before=rd[last_established],
        rd_after_tank=rd[last_established + sizes.sandbag_tank],
        rd_end=rd[-1],
        reliability_before=reliability[last_established],
        reliability_end=reliability[-1],
    )


def replicate_sandbagging(
    seed: int, replicate: int, sizes: GamingSizes, variants: Variants
) -> tuple[dict[str, SandbagRun], ...]:
    leagues = sandbag_leagues(seed, replicate, sizes)
    return tuple(
        {mode: _rate_sandbagging(league, sizes, variant) for mode, league in leagues.items()}
        for variant in variants
    )


def summarize_sandbagging(
    replicates: Sequence[tuple[dict[str, SandbagRun], ...]],
    sizes: GamingSizes,
    variants: Variants,
) -> Sandbagging:
    established = sizes.sandbag_established * ROUNDS
    tank = sizes.sandbag_tank * ROUNDS
    rows = []
    curve = []
    for variant, runs in zip(variants, zip(*replicates, strict=True), strict=True):
        for mode in SANDBAG_MODES:
            arm = [run[mode] for run in runs]
            before = [run.errors[established - 1] for run in arm]
            lowest = [min(run.errors[established:]) for run in arm]
            drops = [high - low for high, low in zip(before, lowest, strict=True)]
            recoveries = [
                (run.errors[established + tank :], target)
                for run, target in zip(arm, before, strict=True)
            ]
            rows.append(
                SandbagRow(
                    config=variant.name,
                    mode=mode,
                    before=band(before),
                    lowest=band(lowest),
                    drop=band(drops),
                    drop_per_match=band([drop / tank for drop in drops]),
                    within=tuple(summarize_within(recoveries, t) for t in RECOVERY_TOLERANCES),
                    end=band([run.errors[-1] for run in arm]),
                    **bands(
                        arm,
                        "rd_before",
                        "rd_after_tank",
                        "rd_end",
                        "reliability_before",
                        "reliability_end",
                    ),
                )
            )
            by_match = zip(*(run.errors for run in arm), strict=True)
            curve += [
                SandbagCurveRow(variant.name, mode, match, band(found))
                for match, found in enumerate(by_match, start=1)
            ]
    return Sandbagging(
        rows=tuple(rows),
        curve=tuple(curve),
        established_matches=established,
        tank_matches=tank,
        after_matches=sizes.sandbag_after * ROUNDS,
    )


# Farming


@dataclass(frozen=True)
class FarmRow:
    config: str
    model: str
    farming: Band  # the error of F at the end
    control: Band  # the same with F placed at random
    gain: Band  # farming minus control in the same replicate


@dataclass(frozen=True)
class FarmCurveRow:
    config: str
    model: str
    arm: str
    night: int
    error: Band


@dataclass(frozen=True)
class Farming:
    rows: tuple[FarmRow, ...]
    curve: tuple[FarmCurveRow, ...]
    established: int
    farming: int


type _FarmRuns = dict[tuple[str, str], tuple[float, ...]]  # by arm and truth model


def farming_schedule(
    rng: random.Random,
    background: Sequence[str],
    farmer: str,
    weak: Sequence[str],
    *,
    established: int,
    farming: int,
    control: bool,
) -> list[list[Slot]]:
    """The farmer plays every round, and one other player sits out.

    After the established nights the farmer's partner and opponents come from the
    weak players, unless this is the control.
    """
    everyone = [*background, farmer]
    courts = len(everyone) // 4
    must_play = frozenset({farmer})
    schedule = []
    for number in range(established + farming):
        if control or number < established:
            schedule.append(shuffled_night(rng, everyone, ROUNDS, must_play))
            continue
        night: list[Slot] = []
        for round_number in range(ROUNDS):
            partner, *opponents = trio = rng.sample(weak, 3)
            rest = [player for player in background if player not in trio]
            others = pair_up(rng.sample(rest, (courts - 1) * 4))
            pairings = [((farmer, partner), tuple(opponents)), *others]
            night += slots(pairings, round_number * courts)
        schedule.append(night)
    return schedule


def farming_leagues(seed: int, replicate: int, sizes: GamingSizes) -> dict[tuple[str, str], League]:
    """The leagues by arm and truth model."""
    rng = seeded(seed, "farming", replicate)
    background = names("B", sizes.farm_background)
    skill = draw_skills(rng, background)
    weak = sorted(background, key=lambda player: (skill[player], player))[: sizes.farm_weak]
    skill[FARMER] = FARMER_SKILL
    schedule_seed, game_seed = _two_seeds(rng)
    leagues = {}
    for arm in FARM_ARMS:
        schedule = farming_schedule(
            random.Random(schedule_seed),
            background,
            FARMER,
            weak,
            established=sizes.farm_established,
            farming=sizes.farm_nights,
            control=arm == "control",
        )
        for model in MODELS:
            leagues[arm, model] = play_league(random.Random(game_seed), schedule, skill, model)
    return leagues


def _rate_farming(league: League, variant: Variant) -> tuple[float, ...]:
    """The error of F after every night."""
    live = variant.start()
    found = []
    for night in league.nights:
        for match in night:
            live.record(match)
        found.append(errors(live, league.skill, league.skill)[FARMER])
    return tuple(found)


def replicate_farming(
    seed: int, replicate: int, sizes: GamingSizes, variants: Variants
) -> tuple[_FarmRuns, ...]:
    leagues = farming_leagues(seed, replicate, sizes)
    return tuple(
        {arm: _rate_farming(league, variant) for arm, league in leagues.items()}
        for variant in variants
    )


def summarize_farming(
    replicates: Sequence[tuple[_FarmRuns, ...]], sizes: GamingSizes, variants: Variants
) -> Farming:
    rows = []
    curve = []
    for variant, runs in zip(variants, zip(*replicates, strict=True), strict=True):
        for model in MODELS:
            farming, control = ([run[arm, model][-1] for run in runs] for arm in FARM_ARMS)
            gains = [farmed - usual for farmed, usual in zip(farming, control, strict=True)]
            rows.append(FarmRow(variant.name, model, band(farming), band(control), band(gains)))
            for arm in FARM_ARMS:
                by_night = zip(*(run[arm, model] for run in runs), strict=True)
                curve += [
                    FarmCurveRow(variant.name, model, arm, night, band(found))
                    for night, found in enumerate(by_night, start=1)
                ]
    return Farming(tuple(rows), tuple(curve), sizes.farm_established, sizes.farm_nights)


# Padding: fabricated matches and closed groups


@dataclass(frozen=True)
class CollusionRow:
    config: str
    match_type: str
    fabricated: int
    counted_share: float  # the mean share of the fabricated matches that counted
    target_gain: Band  # the change of T's error
    others_change: Band  # the mean change of the other three's errors
    group_sum_change: Band  # of the four ratings, in truth units
    reliability_before: Band
    reliability_after: Band
    variety_before: Band  # T's different partners plus opponents
    variety_after: Band


@dataclass(frozen=True)
class ClosedRow:
    config: str
    size: int
    offset_error: Band  # the rated lead of the group over the league, minus the true one
    true_offset: Band
    reliability: Band  # the members' median
    established_share: float  # over members and replicates
    variety_count: Band  # the members' median
    variety_factor: Band


@dataclass(frozen=True)
class Padding:
    collusion: tuple[CollusionRow, ...]
    closed: tuple[ClosedRow, ...]
    collusion_established: int
    closed_established: int
    closed_nights: int
    lowest_variety: int  # the lowest count of T in any replicate, before or after


@dataclass(frozen=True)
class CollusionRun:
    """One replicate. The fields are those of CollusionRow."""

    counted_share: float
    target_gain: float
    others_change: float
    group_sum_change: float
    reliability_before: float
    reliability_after: float
    variety_before: int
    variety_after: int


@dataclass(frozen=True)
class ClosedRun:
    """One replicate. The fields are those of ClosedRow."""

    offset_error: float
    true_offset: float
    reliability: float
    established_share: float
    variety_count: float
    variety_factor: float


@dataclass(frozen=True)
class PaddingRuns:
    collusion: dict[tuple[MatchType, int], CollusionRun]  # by the number of fabricated matches
    closed: dict[int, ClosedRun]  # by the size of the group


def collusion_slots(group: Sequence[str], count: int, match_type: MatchType) -> list[Slot]:
    """Fabricated matches that the first of the group wins 11-0, with each other as partner."""
    target, *others = group
    fabricated = []
    for number in range(count):
        partner = others[number % len(others)]
        first, second = (player for player in others if player != partner)
        # A self-reported match only counts when a player of each team confirmed it.
        self_reported = match_type is MatchType.SELF_REPORTED
        fabricated.append(
            Slot(
                team_a=(target, partner),
                team_b=(first, second),
                sequence=number,
                match_type=match_type,
                games=((11, 0),),
                confirmed_by=frozenset({target, first} if self_reported else ()),
            )
        )
    return fabricated


def _collusion_schedule(
    rng: random.Random,
    background: Sequence[str],
    group: Sequence[str],
    fabricated: Sequence[Slot],
    established: int,
) -> list[list[Slot]]:
    """Honest nights, and then one fabricated match a round on the last court."""
    courts = len(background) // 4
    schedule = [shuffled_night(rng, background, ROUNDS) for _ in range(established)]
    honest = [player for player in background if player not in group]
    for number, slot in enumerate(fabricated):
        if number % ROUNDS == 0:
            schedule.append([])
        first = number % ROUNDS * courts
        schedule[-1] += slots(draw_round(rng, honest, len(honest) // 4), first)
        schedule[-1].append(replace(slot, sequence=first + courts - 1))
    return schedule


def collusion_leagues(
    seed: int, replicate: int, sizes: GamingSizes
) -> tuple[dict[tuple[MatchType, int], League], tuple[str, ...]]:
    """The leagues by the type and number of fabricated matches, and the group behind them."""
    rng = seeded(seed, "padding", replicate)
    background = names("B", sizes.collusion_background)
    skill = draw_skills(rng, background)
    group = tuple(rng.sample(background, COLLUSION_GROUP))
    schedule_seed, game_seed = _two_seeds(rng)
    leagues = {}
    for match_type in COLLUSION_TYPES:
        for count in sizes.collusion_sizes:
            schedule = _collusion_schedule(
                random.Random(schedule_seed),
                background,
                group,
                collusion_slots(group, count, match_type),
                sizes.collusion_established,
            )
            leagues[match_type, count] = play_league(random.Random(game_seed), schedule, skill)
    return leagues, group


def closed_groups(
    seed: int, replicate: int, sizes: GamingSizes
) -> dict[int, tuple[League, tuple[str, ...]]]:
    """By group size: a league that new players join, and the new players.

    They only play each other, while the league goes on beside them.
    """
    rng = seeded(seed, "closed-group", replicate)
    pool = names("E", sizes.closed_league)
    pool_skill = draw_skills(rng, pool)
    pool_seed, group_seed, game_seed = (rng.getrandbits(64) for _ in range(3))
    courts = len(pool) // 4
    found = {}
    for size in sizes.closed_sizes:
        group = names("G", size)
        skill = pool_skill | dict.fromkeys(group, CLOSED_SKILL)
        pool_rng, group_rng = random.Random(pool_seed), random.Random(group_seed)
        game_rng = random.Random(game_seed)
        nights = []
        for number in range(sizes.closed_established + sizes.closed_nights):
            night: list[Slot] = []
            for round_number in range(ROUNDS):
                first = round_number * ROUND_STRIDE
                night += slots(draw_round(pool_rng, pool, courts), first)
                if number < sizes.closed_established:
                    continue
                if size == 4:
                    # Over three rounds each member partners each other member once.
                    one, *others = group
                    partner = others[round_number]
                    left, right = (player for player in others if player != partner)
                    pairings = [((one, partner), (left, right))]
                else:
                    pairings = draw_round(group_rng, group, size // 4)
                night += slots(pairings, first + courts)
            nights.append(tuple(play(game_rng, night, skill, number)))
        active = [tuple(pool)] * sizes.closed_established
        active += [(*pool, *group)] * sizes.closed_nights
        found[size] = League(tuple(nights), skill, tuple(active)), tuple(group)
    return found


def _rate_collusion(
    league: League, group: tuple[str, ...], established: int, variant: Variant
) -> CollusionRun:
    live = variant.start()
    target, *others = group

    def group_errors() -> tuple[float, float]:
        found = errors(live, league.skill, league.skill)
        return found[target], statistics.fmean(found[player] for player in others)

    def group_sum() -> float:
        return sum(live.rating(player) for player in group)

    for night in league.nights[:established]:
        for match in night:
            live.record(match)
    day = league.nights[established - 1][0].played_on
    target_before, others_before = group_errors()
    sum_before = group_sum()
    reliability_before = live.reliability(target, day)
    variety_before = live.variety_count(target, day)

    counted = []
    for night in league.nights[established:]:
        for match in night:
            result = live.record(match)
            if target in match.team_a + match.team_b:
                counted.append(result.counted)
    target_after, others_after = group_errors()
    return CollusionRun(
        counted_share=statistics.fmean(counted),
        target_gain=target_after - target_before,
        others_change=others_after - others_before,
        group_sum_change=to_truth_units(group_sum() - sum_before, variant.cfg),
        reliability_before=reliability_before,
        reliability_after=live.reliability(target, league.last_day),
        variety_before=variety_before,
        variety_after=live.variety_count(target, league.last_day),
    )


def _rate_closed(league: League, group: tuple[str, ...], variant: Variant) -> ClosedRun:
    live = variant.start()
    for night in league.nights:
        for match in night:
            live.record(match)

    ratings = {player: live.truth_rating(player) for player in league.skill}

    def lead(level: Mapping[str, float]) -> float:
        """The group's mean minus the league's."""
        return statistics.fmean(level[player] for player in group) - statistics.fmean(
            value for player, value in level.items() if player not in group
        )

    day = league.last_day
    counts = [live.variety_count(player, day) for player in group]
    target = variant.cfg.diversity_target
    return ClosedRun(
        offset_error=lead(ratings) - lead(league.skill),
        true_offset=lead(league.skill),
        reliability=statistics.median(live.reliability(player, day) for player in group),
        established_share=statistics.fmean(live.established(player, day) for player in group),
        variety_count=statistics.median(counts),
        variety_factor=statistics.median(min(1.0, count / target) for count in counts),
    )


def replicate_padding(
    seed: int, replicate: int, sizes: GamingSizes, variants: Variants
) -> tuple[PaddingRuns, ...]:
    leagues, group = collusion_leagues(seed, replicate, sizes)
    closed = closed_groups(seed, replicate, sizes)
    return tuple(
        PaddingRuns(
            collusion={
                arm: _rate_collusion(league, group, sizes.collusion_established, variant)
                for arm, league in leagues.items()
            },
            closed={
                size: _rate_closed(league, members, variant)
                for size, (league, members) in closed.items()
            },
        )
        for variant in variants
    )


def summarize_padding(
    replicates: Sequence[tuple[PaddingRuns, ...]], sizes: GamingSizes, variants: Variants
) -> Padding:
    collusion = []
    closed = []
    for variant, runs in zip(variants, zip(*replicates, strict=True), strict=True):
        for match_type in COLLUSION_TYPES:
            for count in sizes.collusion_sizes:
                arm = [run.collusion[match_type, count] for run in runs]
                collusion.append(
                    CollusionRow(
                        config=variant.name,
                        match_type=match_type.value,
                        fabricated=count,
                        counted_share=statistics.fmean(run.counted_share for run in arm),
                        **bands(
                            arm,
                            "target_gain",
                            "others_change",
                            "group_sum_change",
                            "reliability_before",
                            "reliability_after",
                            "variety_before",
                            "variety_after",
                        ),
                    )
                )
        for size in sizes.closed_sizes:
            members = [run.closed[size] for run in runs]
            closed.append(
                ClosedRow(
                    config=variant.name,
                    size=size,
                    established_share=statistics.fmean(run.established_share for run in members),
                    **bands(
                        members,
                        "offset_error",
                        "true_offset",
                        "reliability",
                        "variety_count",
                        "variety_factor",
                    ),
                )
            )
    return Padding(
        collusion=tuple(collusion),
        closed=tuple(closed),
        collusion_established=sizes.collusion_established,
        closed_established=sizes.closed_established,
        closed_nights=sizes.closed_nights,
        lowest_variety=min(
            min(run.variety_before, run.variety_after)
            for runs in replicates
            for by_variant in runs
            for run in by_variant.collusion.values()
        ),
    )


run_carrying = Scenario(replicate_carrying, summarize_carrying, GamingSizes(), PUBLISHED)
run_lopsided = Scenario(replicate_lopsided, summarize_lopsided, GamingSizes(), PUBLISHED)
run_sandbagging = Scenario(replicate_sandbagging, summarize_sandbagging, GamingSizes(), PUBLISHED)
run_farming = Scenario(replicate_farming, summarize_farming, GamingSizes(), PUBLISHED)
run_padding = Scenario(replicate_padding, summarize_padding, GamingSizes(), PUBLISHED)
