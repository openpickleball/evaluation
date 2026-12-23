# SPDX-License-Identifier: AGPL-3.0-or-later
"""Four scenarios on how ratings behave over time, without anyone gaming them.

- Ranking recovery: how fast each system puts a pool in the order of true skill.
- Convergence: how many matches a newcomer's rating takes to settle.
- Drift: whether the mean rating of a pool with turnover moves away from the truth.
- Isolation: how far apart two pools are rated that never meet, and how many
  matches between them close the gap.

Each runs under one variant of the engine.
"""

import random
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from open_engine import Match

from ..baselines import DEFAULT_ELO
from ..glicko2 import DEFAULT_GLICKO2
from ..metrics import kendall_tau, spearman
from ..trueskill import DEFAULT_TRUESKILL
from .league import (
    START,
    League,
    Pairing,
    draw_round,
    draw_skills,
    names,
    play,
    seeded,
    slots,
)
from .rating import DEFAULTS, LiveEngine, Variant
from .scenario import Scenario, check_sizes, require
from .summary import Band, WithinSummary, band, bands, some_band, stays_within, summarize_within

ROUNDS = 4  # a night, in ranking recovery and convergence
SYSTEMS = {
    "engine": "OPEN engine",
    "elo": "Elo",
    "glicko2": "Glicko-2",
    "trueskill": "TrueSkill",
}
RECOVERY_BARS = (0.8, 0.9)
ESTABLISHED_PLAYERS = 33
NEWCOMERS = {"low": 3.0, "middle": 3.8, "high": 4.6}
CONVERGENCE_TOLERANCES = (0.25, 0.1)
RELIABILITY_CHECKPOINTS = (1, 5, 10, 20, 40, 80)
DRIFT_PLAYERS = 40
DRIFT_ROUNDS = 3
DRIFT_LEAVE = 0.02
DRIFT_CHECK_WEEKS = (13, 52, 104)
DRIFT_THRESHOLD = 0.01  # a year
ESTABLISHED_MATCHES = 10
WEEKS_A_YEAR = 52
ISOLATION_POOL = 24
ISOLATION_ROUNDS = 3
ISOLATION_MEANS = (3.5, 4.1)
ISOLATION_SD = 0.4
ISOLATION_TOLERANCE = 0.1
ROUND_STRIDE = 100  # between the sequence numbers of two rounds that differ in courts


@dataclass(frozen=True)
class BehaviorSizes:
    """How large each scenario is. The defaults are the published sizes."""

    pool_sizes: tuple[int, ...] = (16, 32, 64)
    recovery_nights: int = 15
    established_nights: int = 20
    newcomer_nights: int = 25
    settle_window: int = 20  # the last matches of a newcomer, whose mean is the settled value
    drift_nights: int = 104
    isolation_nights: int = 30  # in each of the two phases
    cross_rates: tuple[int, ...] = (0, 1, 2, 4, 8)

    def __post_init__(self) -> None:
        least = {
            # On one court the same four players meet in every round, so equal
            # ratings are common and the ranking says little.
            "pool_sizes": 8,
            "drift_nights": 2,  # the first and the last week are compared
            "cross_rates": 0,
        }
        check_sizes(self, least)
        whole = all(size % 4 == 0 for size in self.pool_sizes)
        require(whole, "pool_sizes", "hold multiples of 4")
        most = ISOLATION_POOL // 2 * ISOLATION_ROUNDS  # two of each pool in a match
        require(max(self.cross_rates) <= most, "cross_rates", f"be at most {most}")
        rule = f"be below the {self.newcomer_matches} matches of a newcomer"
        require(self.settle_window < self.newcomer_matches, "settle_window", rule)

    @property
    def newcomer_matches(self) -> int:
        return self.newcomer_nights * ROUNDS


def _play_night(
    rng: random.Random, players: Sequence[str], rounds: int, skill: Mapping[str, float], night: int
) -> tuple[Match, ...]:
    """A night on which each round is drawn after the one before it was played."""
    courts = len(players) // 4
    matches: list[Match] = []
    for number in range(rounds):
        drawn = slots(draw_round(rng, players, courts), number * courts)
        matches += play(rng, drawn, skill, night)
    return tuple(matches)


# Ranking recovery


@dataclass(frozen=True)
class RecoveryRow:
    n_players: int
    system: str
    matches: int  # that each player has played
    spearman: Band
    kendall: Band


@dataclass(frozen=True)
class RecoveryBar:
    n_players: int
    system: str
    bar: float
    matches: int | None  # when the median Spearman first reaches the bar


@dataclass(frozen=True)
class RankingRecovery:
    rows: tuple[RecoveryRow, ...]
    bars: tuple[RecoveryBar, ...]
    max_matches: int


type _Ranking = dict[tuple[int, str, int], tuple[float, float]]  # Spearman and Kendall


def recovery_league(seed: int, replicate: int, sizes: BehaviorSizes, players: int) -> League:
    """A pool in which everyone plays every round."""
    rng = seeded(seed, f"recovery-{players}", replicate)
    pool = names("S", players, digits=3)
    skill = draw_skills(rng, pool)
    nights = tuple(
        _play_night(rng, pool, ROUNDS, skill, night) for night in range(sizes.recovery_nights)
    )
    return League(nights, skill, active=(tuple(pool),) * len(nights))


def _rank_correlation(
    correlation: Callable[[Sequence[float], Sequence[float]], float],
    ratings: Sequence[float],
    truth: Sequence[float],
) -> float:
    """A rank correlation of ratings with true skill, which is 0 when all ratings are equal.

    Such ratings say nothing about the order, and the correlation itself is undefined. An
    equal true skill is an error, because then there is no order to find.
    """
    if len(set(truth)) == 1:
        raise ValueError("a rank correlation needs players whose true skills differ")
    return 0.0 if len(set(ratings)) == 1 else correlation(ratings, truth)


def replicate_recovery(
    seed: int, replicate: int, sizes: BehaviorSizes, variant: Variant
) -> _Ranking:
    """The correlations with true skill, by pool size, system and matches played."""
    found: _Ranking = {}
    for size in sizes.pool_sizes:
        league = recovery_league(seed, replicate, sizes, size)
        truth = list(league.skill.values())
        live = variant.start()
        pools = {
            "elo": DEFAULT_ELO.start(START),
            "glicko2": DEFAULT_GLICKO2.start(START),
            "trueskill": DEFAULT_TRUESKILL.start(START),
        }
        for number, night in enumerate(league.nights, start=1):
            for match in night:
                live.record(match)
                for pool in pools.values():
                    pool.predict_and_update(match)
            ratings = {"engine": {player: live.rating(player) for player in league.skill}}
            ratings |= {system: pool.ratings() for system, pool in pools.items()}
            for system, by_player in ratings.items():
                values = [by_player[player] for player in league.skill]
                key = (size, system, ROUNDS * number)
                found[key] = (
                    _rank_correlation(spearman, values, truth),
                    _rank_correlation(kendall_tau, values, truth),
                )
    return found


def matches_to_bar(curve: Sequence[tuple[int, float]], bar: float) -> int | None:
    """The first number of matches at which the correlation reaches the bar."""
    return next((matches for matches, value in curve if value >= bar), None)


def summarize_recovery(
    runs: Sequence[_Ranking], sizes: BehaviorSizes, variant: Variant
) -> RankingRecovery:
    rows = []
    bars = []
    most = ROUNDS * sizes.recovery_nights
    for size in sizes.pool_sizes:
        for system in SYSTEMS:
            curve = [
                RecoveryRow(
                    n_players=size,
                    system=system,
                    matches=matches,
                    spearman=band([run[size, system, matches][0] for run in runs]),
                    kendall=band([run[size, system, matches][1] for run in runs]),
                )
                for matches in range(ROUNDS, most + 1, ROUNDS)
            ]
            rows += curve
            medians = [(row.matches, row.spearman.median) for row in curve]
            bars += [
                RecoveryBar(size, system, bar, matches_to_bar(medians, bar))
                for bar in RECOVERY_BARS
            ]
    return RankingRecovery(tuple(rows), tuple(bars), max_matches=most)


# Convergence


@dataclass(frozen=True)
class ConvergenceLevel:
    level: str
    true_skill: float
    within: tuple[WithinSummary, ...]
    reliability: tuple[tuple[int, float], ...]  # a match number and the median after it
    settled_minus_true: Band
    settled: Band
    late_change: Band  # from the last judged match to the last one
    end_minus_true: Band
    end_reliability: float  # the median


@dataclass(frozen=True)
class ConvergenceCurveRow:
    level: str
    match: int
    rating: Band
    reliability: float  # the median


@dataclass(frozen=True)
class Convergence:
    levels: tuple[ConvergenceLevel, ...]
    curve: tuple[ConvergenceCurveRow, ...]
    newcomer_matches: int
    settle_window: int


@dataclass(frozen=True)
class NewcomerRun:
    """What the engine says about a newcomer after each of their matches."""

    ratings: tuple[float, ...]
    reliabilities: tuple[float, ...]


def convergence_league(
    seed: int, replicate: int, sizes: BehaviorSizes
) -> tuple[League, dict[str, str]]:
    """An established pool that three newcomers join, and the newcomer of each level.

    One established player sits out each round until the newcomers fill the courts.
    """
    rng = seeded(seed, "convergence", replicate)
    pool = names("E", ESTABLISHED_PLAYERS, digits=3)
    newcomers = {level: f"N-{level}" for level in NEWCOMERS}
    skill = draw_skills(rng, pool)
    skill |= {newcomers[level]: value for level, value in NEWCOMERS.items()}
    active = [tuple(pool)] * sizes.established_nights
    active += [(*pool, *newcomers.values())] * sizes.newcomer_nights
    nights = tuple(
        _play_night(rng, players, ROUNDS, skill, night) for night, players in enumerate(active)
    )
    return League(nights, skill, tuple(active)), newcomers


def replicate_convergence(
    seed: int, replicate: int, sizes: BehaviorSizes, variant: Variant
) -> dict[str, NewcomerRun]:
    league, newcomers = convergence_league(seed, replicate, sizes)
    live = variant.start()
    ratings: dict[str, list[float]] = {level: [] for level in newcomers}
    reliabilities: dict[str, list[float]] = {level: [] for level in newcomers}
    for night in league.nights:
        for match in night:
            live.record(match)
            for level, player in newcomers.items():
                if player in match.team_a + match.team_b:
                    ratings[level].append(live.truth_rating(player))
                    reliabilities[level].append(live.reliability(player, match.played_on))
    return {
        level: NewcomerRun(tuple(ratings[level]), tuple(reliabilities[level]))
        for level in newcomers
    }


def summarize_convergence(
    runs: Sequence[dict[str, NewcomerRun]], sizes: BehaviorSizes, variant: Variant
) -> Convergence:
    total = sizes.newcomer_matches
    judged = total - sizes.settle_window
    levels = []
    curve = []
    for level, true_skill in NEWCOMERS.items():
        ratings = [run[level].ratings for run in runs]
        reliabilities = [run[level].reliabilities for run in runs]
        # Transposed: the median over the replicates after each match.
        reliability = [statistics.median(after) for after in zip(*reliabilities, strict=True)]
        settled = [statistics.fmean(rating[judged:]) for rating in ratings]
        judged_runs = [(r[:judged], target) for r, target in zip(ratings, settled, strict=True)]
        levels.append(
            ConvergenceLevel(
                level=level,
                true_skill=true_skill,
                within=tuple(summarize_within(judged_runs, t) for t in CONVERGENCE_TOLERANCES),
                reliability=tuple(
                    (match, reliability[match - 1])
                    for match in RELIABILITY_CHECKPOINTS
                    if match <= total
                ),
                settled_minus_true=band([value - true_skill for value in settled]),
                settled=band(settled),
                late_change=band([rating[-1] - rating[judged - 1] for rating in ratings]),
                end_minus_true=band([rating[-1] - true_skill for rating in ratings]),
                end_reliability=reliability[-1],
            )
        )
        curve += [
            ConvergenceCurveRow(level, match, band(after), reliability[match - 1])
            for match, after in enumerate(zip(*ratings, strict=True), start=1)
        ]
    return Convergence(tuple(levels), tuple(curve), total, sizes.settle_window)


# Drift


@dataclass(frozen=True)
class DriftWeek:
    week: int
    mean_rating: Band
    rating_sd: Band
    gap: Band  # the mean rating minus the mean true skill
    established_mean: Band | None  # over the active players with 10 or more matches
    established_gap: Band | None


@dataclass(frozen=True)
class Drift:
    slope: Band  # of the gap, a year
    direction: str
    gaps: tuple[tuple[int, Band], ...]  # a week and the gap after it
    rating_sd_end: Band
    true_sd_end: Band
    true_mean: Band  # of the active pool in the last week
    weekly: tuple[DriftWeek, ...]
    weeks: int


@dataclass(frozen=True)
class DriftNight:
    """One pool after one night. The fields are those of DriftWeek."""

    mean_rating: float
    rating_sd: float
    gap: float
    established_mean: float | None
    established_gap: float | None


@dataclass(frozen=True)
class DriftRun:
    nights: tuple[DriftNight, ...]
    slope: float
    true_sd_end: float
    true_mean: float


def drift_league(seed: int, replicate: int, sizes: BehaviorSizes) -> League:
    """A pool of 40. After every night some leave, and a new player replaces each at once."""
    rng = seeded(seed, "drift", replicate)
    pool = names("D", DRIFT_PLAYERS, digits=4)
    skill = draw_skills(rng, pool)
    nights = []
    active = []
    for night in range(sizes.drift_nights):
        nights.append(_play_night(rng, pool, DRIFT_ROUNDS, skill, night))
        active.append(tuple(pool))
        for seat in range(len(pool)):
            if rng.random() < DRIFT_LEAVE:
                pool[seat] = f"D{len(skill) + 1:04d}"
                skill |= draw_skills(rng, [pool[seat]])
    return League(tuple(nights), skill, tuple(active))


def slope_per_year(gaps: Sequence[float]) -> float:
    """The least-squares slope of weekly gaps."""
    return statistics.linear_regression(range(1, len(gaps) + 1), gaps).slope * WEEKS_A_YEAR


def drift_direction(slope: float) -> str:
    if slope > DRIFT_THRESHOLD:
        return "inflation"
    if slope < -DRIFT_THRESHOLD:
        return "deflation"
    return "no clear drift"


def _means(
    live: LiveEngine, skill: Mapping[str, float], players: Sequence[str]
) -> tuple[float, float]:
    """The players' mean rating, and how far it is above their mean true skill."""
    mean = statistics.fmean(live.truth_rating(player) for player in players)
    return mean, mean - statistics.fmean(skill[player] for player in players)


def replicate_drift(seed: int, replicate: int, sizes: BehaviorSizes, variant: Variant) -> DriftRun:
    league = drift_league(seed, replicate, sizes)
    live = variant.start()
    nights = []
    for night, active in zip(league.nights, league.active, strict=True):
        for match in night:
            live.record(match)
        mean, gap = _means(live, league.skill, active)
        old = [player for player in active if live.played(player) >= ESTABLISHED_MATCHES]
        old_mean, old_gap = _means(live, league.skill, old) if old else (None, None)
        spread = statistics.pstdev(live.truth_rating(player) for player in active)
        nights.append(DriftNight(mean, spread, gap, old_mean, old_gap))
    truth = [league.skill[player] for player in league.active[-1]]
    return DriftRun(
        nights=tuple(nights),
        slope=slope_per_year([night.gap for night in nights]),
        true_sd_end=statistics.pstdev(truth),
        true_mean=statistics.fmean(truth),
    )


def summarize_drift(runs: Sequence[DriftRun], sizes: BehaviorSizes, variant: Variant) -> Drift:
    weekly = []
    for week, nights in enumerate(zip(*(run.nights for run in runs), strict=True), start=1):
        old = [night for night in nights if night.established_mean is not None]
        weekly.append(
            DriftWeek(
                week=week,
                **bands(nights, "mean_rating", "rating_sd", "gap"),
                established_mean=some_band([night.established_mean for night in old]),
                established_gap=some_band([night.established_gap for night in old]),
            )
        )
    end = bands(runs, "slope", "true_sd_end", "true_mean")
    return Drift(
        **end,
        direction=drift_direction(end["slope"].median),
        gaps=tuple((week.week, week.gap) for week in weekly if week.week in DRIFT_CHECK_WEEKS),
        rating_sd_end=weekly[-1].rating_sd,
        weekly=tuple(weekly),
        weeks=sizes.drift_nights,
    )


# Isolation


@dataclass(frozen=True)
class IsolationRate:
    cross: int  # matches between the pools a night
    offset_end: Band
    nights_to_within: float | None  # the median over the replicates that got within
    cross_matches_to_within: float | None  # the same in matches. None at a rate of 0
    never: int
    spearman_end: Band


@dataclass(frozen=True)
class IsolationCurveRow:
    cross: int
    night: int
    offset: Band


@dataclass(frozen=True)
class Isolation:
    offset_phase1: Band
    spearman_phase1: Band
    rates: tuple[IsolationRate, ...]
    curve: tuple[IsolationCurveRow, ...]
    nights: int  # in each phase
    true_offset: Band


@dataclass(frozen=True)
class IsolationLeagues:
    """The same two pools, and the same first phase, for every rate of cross-pool matches."""

    by_rate: dict[int, League]
    pool_a: tuple[str, ...]
    pool_b: tuple[str, ...]


@dataclass(frozen=True)
class IsolationRun:
    """Both pools under one rate. An offset is the rated lead of pool B minus the true one."""

    offsets: tuple[float, ...]  # after every night of both phases
    spearman_phase1: float
    spearman_end: float
    true_offset: float


def _cross_round(
    rng: random.Random, pool_a: Sequence[str], pool_b: Sequence[str], cross: int
) -> list[Pairing]:
    """Matches between the pools, then as many as fit inside each pool.

    With an odd number of cross-pool matches, two players of each pool sit out.
    """
    from_a, from_b = rng.sample(pool_a, 2 * cross), rng.sample(pool_b, 2 * cross)
    pairings: list[Pairing] = [
        ((from_a[at], from_a[at + 1]), (from_b[at], from_b[at + 1]))
        for at in range(0, 2 * cross, 2)
    ]
    for pool, taken in ((pool_a, from_a), (pool_b, from_b)):
        rest = [player for player in pool if player not in taken]
        pairings += draw_round(rng, rest, len(rest) // 4)
    return pairings


def isolation_leagues(seed: int, replicate: int, sizes: BehaviorSizes) -> IsolationLeagues:
    """Every second phase starts from one state of the generator, so only the rate differs."""
    rng = seeded(seed, "isolation", replicate)
    pool_a, pool_b = names("A", ISOLATION_POOL), names("B", ISOLATION_POOL)
    skill: dict[str, float] = {}
    for pool, mean in zip((pool_a, pool_b), ISOLATION_MEANS, strict=True):
        skill |= draw_skills(rng, pool, mean, ISOLATION_SD)

    def phase(first_night: int, rate: int) -> tuple[tuple[Match, ...], ...]:
        nights = []
        for night in range(first_night, first_night + sizes.isolation_nights):
            matches: list[Match] = []
            for number in range(ISOLATION_ROUNDS):
                # The k-th cross-pool match of a night is in round k mod 3.
                cross = len(range(number, rate, ISOLATION_ROUNDS))
                drawn = _cross_round(rng, pool_a, pool_b, cross)
                matches += play(rng, slots(drawn, number * ROUND_STRIDE), skill, night)
            nights.append(tuple(matches))
        return tuple(nights)

    apart = phase(0, rate=0)
    state = rng.getstate()
    by_rate = {}
    for rate in sizes.cross_rates:
        rng.setstate(state)
        nights = apart + phase(sizes.isolation_nights, rate)
        by_rate[rate] = League(nights, skill, active=(tuple(skill),) * len(nights))
    return IsolationLeagues(by_rate, tuple(pool_a), tuple(pool_b))


def replicate_isolation(
    seed: int, replicate: int, sizes: BehaviorSizes, variant: Variant
) -> dict[int, IsolationRun]:
    leagues = isolation_leagues(seed, replicate, sizes)

    def rate_league(league: League) -> IsolationRun:
        truth = list(league.skill.values())
        live = variant.start()
        offsets = []
        correlations = []
        for night in league.nights:
            for match in night:
                live.record(match)
            _, gap_a = _means(live, league.skill, leagues.pool_a)
            _, gap_b = _means(live, league.skill, leagues.pool_b)
            offsets.append(gap_b - gap_a)
            if len(offsets) in (sizes.isolation_nights, len(league.nights)):
                values = [live.rating(player) for player in league.skill]
                correlations.append(_rank_correlation(spearman, values, truth))
        phase1, end = correlations
        mean_a, mean_b = (
            statistics.fmean(league.skill[player] for player in pool)
            for pool in (leagues.pool_a, leagues.pool_b)
        )
        return IsolationRun(tuple(offsets), phase1, end, true_offset=mean_b - mean_a)

    return {rate: rate_league(league) for rate, league in leagues.by_rate.items()}


def summarize_isolation(
    runs: Sequence[dict[int, IsolationRun]], sizes: BehaviorSizes, variant: Variant
) -> Isolation:
    phase1_end = sizes.isolation_nights - 1
    rates = []
    curve = []
    for rate in sizes.cross_rates:
        at_rate = [run[rate] for run in runs]
        # Index 0 is the end of phase 1, so an index is a number of nights of phase 2.
        found = [
            stays_within(run.offsets[phase1_end:], target=0, tolerance=ISOLATION_TOLERANCE)
            for run in at_rate
        ]
        nights = [night for night in found if night is not None]
        rates.append(
            IsolationRate(
                cross=rate,
                offset_end=band([run.offsets[-1] for run in at_rate]),
                nights_to_within=float(statistics.median(nights)) if nights else None,
                cross_matches_to_within=(
                    float(statistics.median(rate * night for night in nights))
                    if nights and rate
                    else None
                ),
                never=len(found) - len(nights),
                spearman_end=band([run.spearman_end for run in at_rate]),
            )
        )
        by_night = zip(*(run.offsets for run in at_rate), strict=True)
        curve += [
            IsolationCurveRow(rate, night, band(offsets))
            for night, offsets in enumerate(by_night, start=1)
        ]
    # The first phase is the same at every rate.
    first = [run[sizes.cross_rates[0]] for run in runs]
    return Isolation(
        offset_phase1=band([run.offsets[phase1_end] for run in first]),
        **bands(first, "spearman_phase1", "true_offset"),
        rates=tuple(rates),
        curve=tuple(curve),
        nights=sizes.isolation_nights,
    )


run_recovery = Scenario(replicate_recovery, summarize_recovery, BehaviorSizes(), DEFAULTS)
run_convergence = Scenario(replicate_convergence, summarize_convergence, BehaviorSizes(), DEFAULTS)
run_drift = Scenario(replicate_drift, summarize_drift, BehaviorSizes(), DEFAULTS)
run_isolation = Scenario(replicate_isolation, summarize_isolation, BehaviorSizes(), DEFAULTS)
