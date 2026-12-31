# SPDX-License-Identifier: AGPL-3.0-or-later
"""The study of how many matches a retune, its test and the official-rating check need.

The seed, the sizes, the worlds and the bars were fixed before any result was seen, in
docs/plans/2026-12-31-match-count-study.md. The pass rule, the intervals, the eligibility and the
Elo baseline are the evaluation's own. Every league is made up.
"""

import math
import random
import statistics
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from itertools import product

from open_engine import (
    Config,
    GameFormat,
    Match,
    MatchType,
    PrequentialPrediction,
    RatingFormat,
    calibrate_win_probability,
    expected_point_share,
    ledger_order,
    prequential_predictions,
)

from ..baselines import DEFAULT_ELO, ELO_GRID, fit, probabilities
from ..criteria import GAIN_BAR, NON_INFERIORITY_BAR
from ..eligibility import RALLY_DOUBLES, SIDE_OUT_DOUBLES, SIDE_OUT_SINGLES, Group, eligible
from ..intervals import Interval
from ..metrics import brier, favourite_bias, log_loss
from .league import START, TRUTH_SCALE, seeded
from .shared_intervals import SharedIntervals
from .standin_games import play_to
from .suite import in_processes

NAME = "match-counts"
SEED = 20261231
LOCKED = Config.published("v2")
STEPS = (0.8, 0.9, 1.0, 1.1, 1.2)  # within the engine's change cap of 20%
NO_CHANGE = (1.0, 1.0)
GRID = (NO_CHANGE, *(pair for pair in product(STEPS, STEPS) if pair != NO_CHANGE))
# The candidates that get intervals: K, then win calibration, each moved by the whole cap.
EDGES = tuple(pair for pair in product((0.8, 1.0, 1.2), repeat=2) if pair != NO_CHANGE)
LEAST_GAIN = 0.001
BIAS_LIMIT = 0.03
PLAYERS = 720
SESSIONS = 20  # a week, over all clubs
ROUNDS = 4
COURTS = 3
LOCK_AT = 5000  # eligible matches before the lock in the retune part
FIT_SIZES = (1000, 2500, 5000)
TEST_SIZES = (400, 1000, 2000, 3500, 5000)
GATE_HISTORY = 1000
GATE_SIZES = (400, 1000, 2000, 3500)
MOST_WEEKS = 500  # far more than any world needs, so that a mistake cannot play forever

type Change = tuple[float, float]


@dataclass(frozen=True)
class World:
    name: str
    clubs: int = 10
    form: tuple[float, float] = (0.6, 0.6)  # each club's form SD is drawn from this range
    step_sd: float = 0.0  # of each skill, a week
    club_sd: float = 0.2  # of the clubs' mean skills
    visits: float = 0.05  # the chance that a seat goes to a player of any club


RETUNE_WORLDS = (
    World("steady skill"),
    World("changing skill", step_sd=0.05),
    World("little noise", form=(0.2, 0.2), step_sd=0.05),
    World("clubs apart", club_sd=0.4, visits=0.01),
    World("one club", clubs=1),
)
VARIETY_CLUBS = (1, 2, 5, 10, 20)
VARIETY_WORLDS = tuple(
    World(f"mixed noise, {count} clubs", clubs=count, form=(0.1, 1.1)) for count in VARIETY_CLUBS
)
GATE_WORLDS = RETUNE_WORLDS[:3]
GATE_GROUPS: tuple[Group, ...] = (SIDE_OUT_DOUBLES, SIDE_OUT_SINGLES, RALLY_DOUBLES)


@dataclass(frozen=True)
class Sizes:
    leagues: int = 200


@dataclass(frozen=True)
class Task:
    seed: int
    number: int
    part: str  # "retune", "variety" or "gate"
    world: World
    group: Group = SIDE_OUT_DOUBLES


@dataclass(frozen=True)
class Row:
    """One number of one league. passed is None where nothing is decided."""

    part: str
    world: str
    group: str
    what: str
    size: int
    estimate: float
    half_width: float
    passed: bool | None


def changed(change: Change) -> Config:
    k, a = change
    calibration = {
        scoring: value * a for scoring, value in LOCKED.win_calibration_by_scoring.items()
    }
    return replace(
        LOCKED,
        k_min=LOCKED.k_min * k,
        k_max=LOCKED.k_max * k,
        win_calibration_by_scoring=calibration,
    )


def play_world(rng: random.Random, world: World, group: Group, enough: int) -> list[Match]:
    """Weeks of play until there are enough eligible matches, in order of play."""
    # Not `is`: a group that came from another process is an equal copy.
    singles = group == SIDE_OUT_SINGLES
    side = 1 if singles else 2
    rules = GameFormat(scoring=group.scoring)
    rating_format = RatingFormat.SINGLES if singles else RatingFormat.DOUBLES
    homes: list[list[str]] = []
    skill: dict[str, float] = {}
    form: list[float] = []
    for club in range(world.clubs):
        mean = rng.gauss(3.8, world.club_sd)
        form.append(rng.uniform(*world.form))
        home = [f"C{club:02d}P{number:03d}" for number in range(PLAYERS // world.clubs)]
        homes.append(home)
        skill.update({player: rng.gauss(mean, 0.5) for player in home})
    everyone = list(skill)
    seats = 2 * side * COURTS
    played: list[Match] = []
    week = 0
    while len(played) < enough or len(eligible(played, LOCKED, group=group)) < enough:
        if week >= MOST_WEEKS:
            raise RuntimeError(f"{world.name} has too few eligible matches of {group.name}")
        # The eligible matches are counted every fifth week, because each count reads them all.
        for _ in range(5):
            for session in range(SESSIONS):
                club = session * world.clubs // SESSIONS
                present = rng.sample(homes[club], seats)
                for seat in range(seats):
                    visitor = rng.choice(everyone)
                    if rng.random() < world.visits and visitor not in present:
                        present[seat] = visitor
                for turn in range(ROUNDS):
                    rng.shuffle(present)
                    for court in range(COURTS):
                        four = present[2 * side * court : 2 * side * (court + 1)]
                        team_a, team_b = tuple(four[:side]), tuple(four[side:])
                        edge = (
                            statistics.fmean(skill[player] for player in team_a)
                            - statistics.fmean(skill[player] for player in team_b)
                            + rng.gauss(0, form[club])
                        )
                        share = expected_point_share(edge, 0, TRUTH_SCALE)
                        played.append(
                            Match(
                                match_id=f"w{week:03d}s{session:02d}r{turn}c{court}",
                                team_a=team_a,
                                team_b=team_b,
                                games=(play_to(rng, share, rules),),
                                played_on=START + timedelta(weeks=week, days=session % 7),
                                rating_format=rating_format,
                                match_type=MatchType.LEAGUE,
                                game_format=rules,
                                sequence=session * 100 + turn * 10 + court,
                            )
                        )
            for player in everyone if world.step_sd else ():
                skill[player] += rng.gauss(0, world.step_sd)
            week += 1
    return sorted(played, key=ledger_order)


def predictions(
    ledger: Sequence[Match], cfg: Config, group: Group, wanted: Sequence[Match]
) -> list[PrequentialPrediction]:
    """The predictions for these matches, in their order."""
    found = {
        one.match_id: one
        for one in prequential_predictions(
            ledger,
            cfg=cfg,
            scoring=group.scoring,
            burn_in_matches=0,
            mode="scheduled",
            score_from=wanted[0].played_on,
        )
    }
    return [found[match.match_id] for match in wanted]


def ships(brier_gain: Interval, log_loss_gain: Interval) -> bool:
    """The parameter-set rule of METHOD.md section 9, with the least gain of this plan."""
    gain = brier_gain.low > GAIN_BAR or log_loss_gain.low > GAIN_BAR
    not_worse = brier_gain.low > NON_INFERIORITY_BAR
    return gain and not_worse and brier_gain.estimate >= LEAST_GAIN


def run_league(task: Task) -> list[Row]:
    scenario = f"{NAME}, {task.part}, {task.world.name}, {task.group.name}"
    rng = seeded(task.seed, scenario, task.number)
    if task.part == "gate":
        return list(_gate(rng, task))
    return list(_retune(rng, task))


def _retune(rng: random.Random, task: Task) -> Iterator[Row]:
    ledger = play_world(rng, task.world, task.group, LOCK_AT + max(TEST_SIZES))
    scored = eligible(ledger, LOCKED)[: LOCK_AT + max(TEST_SIZES)]
    won = [match.games[0][0] > match.games[0][1] for match in scored]
    raw = {}
    for k in STEPS:
        found = predictions(ledger, changed((k, 1.0)), task.group, scored)
        raw[k] = [one.win_probability_raw for one in found]
    declared = LOCKED.win_calibration_by_scoring[task.group.scoring]

    # With win_weight 0 the calibration moves no rating, so one replay serves all its values.
    def chances(change: Change) -> list[float]:
        k, a = change
        return [calibrate_win_probability(p, declared * a) for p in raw[k]]

    played = {change: chances(change) for change in GRID}
    losses = {
        change: [brier(p, w) for p, w in zip(ours, won, strict=True)]
        for change, ours in played.items()
    }
    base = losses[NO_CHANGE]

    def gains(change: Change) -> list[float]:
        return [old - new for old, new in zip(base, losses[change], strict=True)][LOCK_AT:]

    def row(what: str, size: int, estimate: float, half: float, passed: bool | None) -> Row:
        return Row(task.part, task.world.name, task.group.name, what, size, estimate, half, passed)

    for change in GRID[1:]:
        for size in (3500, max(TEST_SIZES)):
            mean = statistics.fmean(gains(change)[:size])
            yield row(f"mean {label(change)}", size, mean, 0, None)
    if task.part == "variety":
        return
    later = scored[LOCK_AT:]
    window = [_Played(match) for match in later]
    shared = {size: SharedIntervals(window[:size]) for size in TEST_SIZES}

    def test(change: Change, size: int) -> tuple[Interval, bool]:
        first = slice(LOCK_AT, LOCK_AT + size)
        log_gains = [
            log_loss(old, w) - log_loss(new, w)
            for old, new, w in zip(
                played[NO_CHANGE][first], played[change][first], won[first], strict=True
            )
        ]
        on_brier = shared[size].interval(gains(change)[:size])
        return on_brier, ships(on_brier, shared[size].interval(log_gains))

    for change, size in product(EDGES, TEST_SIZES):
        interval, passed = test(change, size)
        yield row(f"test {label(change)}", size, interval.estimate, _half(interval), passed)
    for size in FIT_SIZES:
        # The first matches of the league, as when a fit is made early.
        chosen = min(GRID, key=lambda change: math.fsum(losses[change][:size]))
        passed = chosen != NO_CHANGE and test(chosen, 3500)[1]
        yield row(f"fit {label(chosen)}", size, statistics.fmean(gains(chosen)), 0, passed)


def _gate(rng: random.Random, task: Task) -> Iterator[Row]:
    group = task.group
    ledger = play_world(rng, task.world, group, GATE_HISTORY + max(GATE_SIZES))
    scored = eligible(ledger, LOCKED, group=group)[: GATE_HISTORY + max(GATE_SIZES)]
    window = scored[GATE_HISTORY:]
    ours = predictions(ledger, LOCKED, group, window)
    lock: date = scored[GATE_HISTORY - 1].played_on
    elo = fit([m for m in ledger if m.played_on <= lock], LOCKED, ELO_GRID, DEFAULT_ELO, group)
    theirs = probabilities(ledger, elo.settings, group.formats)
    bias = [favourite_bias(one.expected, one.actual) for one in ours]
    lead = [
        brier(calibrate_win_probability(theirs[one.match_id], elo.a), one.team_a_won)
        - brier(one.win_probability, one.team_a_won)
        for one in ours
    ]
    slower_faster = {}
    for k in (0.8, 1.2):
        found = predictions(ledger, changed((k, 1.0)), group, window)
        slower_faster[k] = [
            brier(old.win_probability, old.team_a_won) - brier(new.win_probability, new.team_a_won)
            for old, new in zip(ours, found, strict=True)
        ]

    def row(what: str, size: int, interval: Interval, passed: bool) -> Row:
        estimate, half = interval.estimate, _half(interval)
        return Row(task.part, task.world.name, group.name, what, size, estimate, half, passed)

    for size in GATE_SIZES:
        shared = SharedIntervals(ours[:size])
        on_bias = shared.interval(bias[:size])
        on_lead = shared.interval(lead[:size])
        level = -BIAS_LIMIT < on_bias.low and on_bias.high < BIAS_LIMIT
        no_worse = on_lead.low > NON_INFERIORITY_BAR
        yield row("bias", size, on_bias, level)
        yield row("lead over Elo", size, on_lead, no_worse)
        yield row("both", size, on_lead, level and no_worse)
        for k, values in slower_faster.items():
            harm = shared.interval(values[:size])
            # passed says that the check caught the change as clearly worse.
            yield row(f"harm {label((k, 1.0))}", size, harm, harm.high < 0)


class _Played:
    """What an interval reads of a match."""

    def __init__(self, match: Match) -> None:
        self.match_id = match.match_id
        self.played_on = match.played_on
        self.players = match.team_a + match.team_b


def label(change: Change) -> str:
    return f"K x{change[0]:g}, calibration x{change[1]:g}"


def _half(interval: Interval) -> float:
    return (interval.high - interval.low) / 2


def tasks(seed: int, sizes: Sizes) -> list[Task]:
    numbers = range(1, sizes.leagues + 1)
    found = [Task(seed, n, "retune", world) for world in RETUNE_WORLDS for n in numbers]
    found += [Task(seed, n, "variety", world) for world in VARIETY_WORLDS for n in numbers]
    found += [
        Task(seed, n, "gate", world, group)
        for world in GATE_WORLDS
        for group in GATE_GROUPS
        for n in numbers
    ]
    return found


def run_match_counts(seed: int, sizes: Sizes, jobs: int) -> list[Row]:
    return [row for rows in in_processes(run_league, tasks(seed, sizes), jobs) for row in rows]
