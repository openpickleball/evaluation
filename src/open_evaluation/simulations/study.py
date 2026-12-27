# SPDX-License-Identifier: AGPL-3.0-or-later
"""Compare settings of the engine on simulated leagues.

Every setting rates the same leagues, and each match is predicted before the engine is told
about it. The first leagues of a world are its tuning leagues: they fit the win calibration
of each setting and pick the best setting. Every score comes from the test leagues after them.
A difference is the score of the present setting minus that of another one, paired by league.
Both scores are better when they are lower, so a positive difference favours the other one.
"""

import math
import statistics
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from enum import StrEnum
from functools import cache
from itertools import batched, islice

from open_engine import Config, Match, RatingFormat, ScoringType, match_win_probability

from ..intervals import Interval
from ..metrics import PROBABILITY_CLIP, brier, log_loss
from .league import GAME, Team
from .rating import PUBLISHED, LiveEngine, errors
from .scenario import check_sizes
from .suite import in_processes

PLAYED = "played matches"  # the place of a match that is part of the league
BASES = PUBLISHED
A_GRID = tuple(step / 40 for step in range(2, 121))  # 0.05 to 3.00 in steps of 0.025
FIRST_NIGHTS = 8
ALPHA = 0.05
MATERIAL = 0.001  # the smallest difference in Brier score that counts as a finding


@dataclass(frozen=True)
class Moment:
    """A match in its place in time. It is predicted first, and rated after that."""

    night: int
    place: str | None  # where its prediction is scored, or None when it was never played
    team_a: Team
    team_b: Team
    true_share: float  # team A's share of the points, as true skill gives it
    a_won: bool | None  # what was played, whatever was entered
    settled: bool  # each player had enough entered matches before it
    entered: Match | None  # what the engine is told, if anything


@dataclass(frozen=True)
class SimulatedLeague:
    moments: tuple[Moment, ...]
    skill: Mapping[str, float]  # true skill at the end
    group: tuple[str, ...]  # players who mostly meet each other, if the league has any


# A part goes to other processes, so its functions have to be importable by name.


@dataclass(frozen=True)
class Setting:
    name: str
    change: Callable[[Config], Config]


@dataclass(frozen=True)
class World:
    name: str
    places: tuple[str, ...]  # where the settings are compared
    play: Callable[[int, int, int], SimulatedLeague]  # from a seed, a number and the nights


@dataclass(frozen=True)
class Part:
    name: str
    worlds: tuple[World, ...]
    settings: tuple[Setting, ...]  # the present one first
    look: Callable[[SimulatedLeague], tuple[float, ...]]  # what else to keep of a test league


@dataclass(frozen=True)
class StudySizes:
    tuning: int  # leagues a world
    test: int
    nights: int

    def __post_init__(self) -> None:
        check_sizes(self, {"test": 2})


# The interval and the verdict


@cache
def t_critical(tail: float, df: int) -> float:
    """The value that a t variable exceeds with the chance tail."""
    low, high = 0.0, 1.0
    while _t_tail(high, df) > tail:
        low, high = high, high * 2
    while low < (middle := (low + high) / 2) < high:
        if _t_tail(middle, df) > tail:
            low = middle
        else:
            high = middle
    return high


def _t_tail(t: float, df: int) -> float:
    """The chance of more than t, from the finite series for a whole number of degrees."""
    angle = math.atan(t / math.sqrt(df))
    sine, square = math.sin(angle), math.cos(angle) ** 2
    odd = df % 2
    term = math.cos(angle) if odd else 1.0
    terms = []
    for at in range(2 + odd, df + 1, 2):
        terms.append(term)
        term *= square * (at - 1) / at
    within = sine * math.fsum(terms)
    if odd:
        within = (angle + within) * 2 / math.pi
    return (1 - within) / 2


def paired_interval(differences: Sequence[float], tail: float) -> Interval:
    """The t interval of the mean, with the chance tail on each side."""
    count = len(differences)
    if count < 2:
        raise ValueError("an interval needs at least two leagues")
    estimate = statistics.fmean(differences)
    error = statistics.stdev(differences) / math.sqrt(count)
    half = t_critical(tail, count - 1) * error
    return Interval(estimate, estimate - half, estimate + half)


class Verdict(StrEnum):
    BETTER = "better"
    WORSE = "worse"
    NO_MATERIAL_DIFFERENCE = "no material difference"
    NOT_SETTLED = "not settled"


def verdict(corrected: Interval, bar: float = MATERIAL) -> Verdict:
    """The first that fits, for a difference that matters from the bar on."""
    if corrected.low > 0 and corrected.estimate >= bar:
        return Verdict.BETTER
    if corrected.high < 0 and corrected.estimate <= -bar:
        return Verdict.WORSE
    if -bar <= corrected.low and corrected.high <= bar:
        return Verdict.NO_MATERIAL_DIFFERENCE
    return Verdict.NOT_SETTLED


def comparisons_in(parts: Iterable[Part]) -> int:
    """Every other setting in every place, under each base and each of the two calibrations."""
    return sum(
        (len(part.settings) - 1) * len(world.places) * len(BASES) * 2
        for part in parts
        for world in part.worlds
    )


# One league under one setting


class _Predicting(LiveEngine):
    def chance(self, team_a: Team, team_b: Team) -> float:
        """The chance that team A wins a game, before the win calibration."""
        share = self._engine.predict_point_share(team_a, team_b, RatingFormat.DOUBLES)
        return match_win_probability(share, GAME, 1)


def evidence(league: SimulatedLeague, cfg: Config) -> tuple[list[float | None], LiveEngine]:
    """For each moment the log odds that the engine gave to what happened, and the engine after.

    They are the odds before the win calibration. A match that was never played has none.
    """
    live = _Predicting(cfg)
    found: list[float | None] = []
    for moment in league.moments:
        if moment.a_won is None:
            found.append(None)
        else:
            chance = live.chance(moment.team_a, moment.team_b)
            clipped = min(max(chance, PROBABILITY_CLIP), 1 - PROBABILITY_CLIP)
            log_odds = math.log(clipped / (1 - clipped))
            found.append(log_odds if moment.a_won else -log_odds)
        if moment.entered is not None:
            live.record(moment.entered)
    return found, live


def calibrated(log_odds: float, a: float) -> float:
    """The engine's calibrate_win_probability, for a chance given as its log odds."""
    z = a * log_odds
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    e = math.exp(z)
    return e / (1 + e)


@dataclass(frozen=True)
class Means:
    """Mean scores, of settled matches unless the name says early. None without such a match."""

    brier_own_a: float | None  # the main measure
    brier_present_a: float | None  # the second measure
    brier_published_a: float | None
    log_loss_own_a: float | None
    log_loss_present_a: float | None
    brier_nights_1_to_8: float | None
    brier_later_nights: float | None
    brier_early: float | None


@dataclass(frozen=True)
class EndError:
    """How far the ratings are from true skill at the end, on the scale of true skill."""

    pool: float
    group: float | None
    offset: float | None


def _mean(values: Iterable[float | None]) -> float | None:
    """The mean of the values that there are."""
    known = [value for value in values if value is not None]
    return statistics.fmean(known) if known else None


def _means(
    league: SimulatedLeague,
    found: Sequence[float | None],
    place: str,
    own: float,
    present: float,
    published: float,
) -> Means:
    here = [
        (moment, log_odds)
        for moment, log_odds in zip(league.moments, found, strict=True)
        if moment.place == place and log_odds is not None
    ]
    settled = [log_odds for moment, log_odds in here if moment.settled]
    with_own, with_present, with_published = (
        [calibrated(log_odds, a) for log_odds in settled] for a in (own, present, published)
    )
    nights = [moment.night for moment, _ in here if moment.settled]
    scores = [brier(chance, True) for chance in with_own]
    by_night = list(zip(nights, scores, strict=True))
    return Means(
        brier_own_a=_mean(scores),
        brier_present_a=_mean(brier(chance, True) for chance in with_present),
        brier_published_a=_mean(brier(chance, True) for chance in with_published),
        log_loss_own_a=_mean(log_loss(chance, True) for chance in with_own),
        log_loss_present_a=_mean(log_loss(chance, True) for chance in with_present),
        brier_nights_1_to_8=_mean(s for night, s in by_night if night < FIRST_NIGHTS),
        brier_later_nights=_mean(s for night, s in by_night if night >= FIRST_NIGHTS),
        brier_early=_mean(
            brier(calibrated(log_odds, own), True)
            for moment, log_odds in here
            if not moment.settled
        ),
    )


def _end_error(live: LiveEngine, league: SimulatedLeague) -> EndError:
    def spread(players: Iterable[str]) -> float:
        found = errors(live, league.skill, players)
        return math.sqrt(statistics.fmean(error**2 for error in found.values()))

    pool = spread(league.skill)
    if not league.group:
        return EndError(pool, None, None)
    by_player = errors(live, league.skill, league.skill)
    group = statistics.fmean(by_player[player] for player in league.group)
    others = statistics.fmean(by_player[p] for p in league.skill if p not in league.group)
    return EndError(pool, spread(league.group), abs(group - others))


# The phases. A process makes one league, rates it under every setting, and returns only sums.


@dataclass(frozen=True)
class _Task:
    world: World
    settings: tuple[Setting, ...]
    seed: int
    number: int
    nights: int

    def play(self) -> SimulatedLeague:
        return self.world.play(self.seed, self.number, self.nights)


def _all_places(world: World) -> tuple[str, ...]:
    """Where predictions are scored. The played matches always are, for the calibration."""
    return tuple(dict.fromkeys((PLAYED, *world.places)))


@dataclass(frozen=True)
class _Tuned:
    """The settled matches of one league, by place, and their Brier sums for each a."""

    matches: tuple[int, ...]
    sums: tuple[tuple[tuple[float, ...], ...], ...]  # by base and setting, and by place


def _tune(task: _Task) -> _Tuned:
    league = task.play()
    places = _all_places(task.world)
    where = [
        [at for at, m in enumerate(league.moments) if m.place == place and m.settled]
        for place in places
    ]
    sums = []
    for base in BASES:
        for setting in task.settings:
            found, _ = evidence(league, setting.change(base.cfg))
            here = [[x for at in chosen if (x := found[at]) is not None] for chosen in where]
            sums.append(
                tuple(
                    tuple(
                        math.fsum(brier(calibrated(log_odds, a), True) for log_odds in chosen)
                        for a in A_GRID
                    )
                    for chosen in here
                )
            )
    return _Tuned(tuple(len(chosen) for chosen in where), tuple(sums))


@dataclass(frozen=True)
class _TestTask(_Task):
    fitted: tuple[float, ...]  # the a of each base and setting
    look: Callable[[SimulatedLeague], tuple[float, ...]]


@dataclass(frozen=True)
class _Tested:
    settled: tuple[int, ...]  # matches, by place
    early: tuple[int, ...]
    means: tuple[tuple[Means, ...], ...]  # by base and setting, and by place
    errors: tuple[EndError, ...]
    look: tuple[float, ...]


def _test(task: _TestTask) -> _Tested:
    league = task.play()
    places = _all_places(task.world)
    kinds = [(moment.place, moment.settled) for moment in league.moments]
    means = []
    ends = []
    fitted = iter(task.fitted)
    for base in BASES:
        published = base.cfg.win_calibration_by_scoring[ScoringType.SIDE_OUT]
        calibrations = list(islice(fitted, len(task.settings)))
        for setting, own in zip(task.settings, calibrations, strict=True):
            found, live = evidence(league, setting.change(base.cfg))
            means.append(
                tuple(
                    _means(league, found, place, own, calibrations[0], published)
                    for place in places
                )
            )
            ends.append(_end_error(live, league))
    return _Tested(
        settled=tuple(kinds.count((place, True)) for place in places),
        early=tuple(kinds.count((place, False)) for place in places),
        means=tuple(means),
        errors=tuple(ends),
        look=task.look(league),
    )


# The results


@dataclass(frozen=True)
class FitRow:
    part: str
    world: str
    base: str
    setting: str
    a: float
    at_bound: bool


@dataclass(frozen=True)
class BestRow:
    """The setting with the lowest main measure on the tuning leagues."""

    part: str
    world: str
    base: str
    place: str
    setting: str
    settings: int  # how many it was picked from, with the present one


@dataclass(frozen=True)
class ScoreRow:
    part: str
    world: str
    base: str
    place: str
    setting: str
    leagues: int  # with a settled match
    settled: int  # matches
    early: int
    means: Means  # over the test leagues, of the mean of each


@dataclass(frozen=True)
class ContrastRow:
    """The present setting minus another one, on the test leagues."""

    part: str
    world: str
    base: str
    place: str
    setting: str
    second: bool  # the second measure, with the calibration of the present setting
    interval: Interval
    corrected: Interval
    verdict: Verdict


@dataclass(frozen=True)
class ErrorRow:
    part: str
    world: str
    base: str
    setting: str
    pool: float
    group: float | None
    offset: float | None


@dataclass(frozen=True)
class StudyResults:
    seed: int
    sizes: StudySizes
    compared: int  # the comparisons that the correction is for
    fits: tuple[FitRow, ...]
    bests: tuple[BestRow, ...]
    scores: tuple[ScoreRow, ...]
    contrasts: tuple[ContrastRow, ...]
    errors: tuple[ErrorRow, ...]
    looks: Mapping[tuple[str, str], tuple[tuple[float, ...], ...]]  # by part and world


def lowest(values: Sequence[float]) -> int:
    """The index of the lowest value, and of the first one in a tie."""
    return min(range(len(values)), key=values.__getitem__)


def _runs(part: Part) -> list[tuple[str, str]]:
    """The bases and settings in the order in which a process rates them."""
    return [(base.name, setting.name) for base in BASES for setting in part.settings]


def _fit(part: Part, world: World, leagues: Sequence[_Tuned]) -> tuple[list[FitRow], list[BestRow]]:
    places = _all_places(world)
    fits = []
    chosen = []
    for run, (base, setting) in enumerate(_runs(part)):
        if not any(league.matches[0] for league in leagues):
            raise ValueError(f"the tuning leagues of {world.name} have no settled match")
        # The played matches come first. The matches of all leagues count the same.
        pooled = [math.fsum(sums) for sums in zip(*(x.sums[run][0] for x in leagues), strict=True)]
        at = lowest(pooled)
        chosen.append(at)
        fits.append(
            FitRow(part.name, world.name, base, setting, A_GRID[at], at in (0, len(A_GRID) - 1))
        )
    bests = []
    size = len(part.settings)
    for first, base in enumerate(BASES):
        for place in world.places:
            where = places.index(place)
            scores = []
            for run in range(first * size, (first + 1) * size):
                score = _mean(
                    league.sums[run][where][chosen[run]] / league.matches[where]
                    for league in leagues
                    if league.matches[where]
                )
                if score is None:
                    raise ValueError(f"the tuning leagues of {world.name} have no settled match")
                scores.append(score)
            best = part.settings[lowest(scores)].name
            bests.append(BestRow(part.name, world.name, base.name, place, best, size))
    return fits, bests


def _score(part: Part, world: World, leagues: Sequence[_Tested]) -> list[ScoreRow]:
    return [
        ScoreRow(
            part.name,
            world.name,
            base,
            place,
            setting,
            leagues=sum(league.settled[where] > 0 for league in leagues),
            settled=sum(league.settled[where] for league in leagues),
            early=sum(league.early[where] for league in leagues),
            means=Means(
                **{
                    field.name: _mean(getattr(x.means[run][where], field.name) for x in leagues)
                    for field in fields(Means)
                }
            ),
        )
        for where, place in enumerate(_all_places(world))
        for run, (base, setting) in enumerate(_runs(part))
    ]


def _contrast(
    part: Part, world: World, leagues: Sequence[_Tested], compared: int
) -> list[ContrastRow]:
    places = _all_places(world)
    size = len(part.settings)
    rows = []
    for place in world.places:
        where = places.index(place)
        for run, (base, setting) in enumerate(_runs(part)):
            if run % size == 0:
                continue
            for second in (False, True):
                differences = []
                for league in leagues:
                    present = league.means[run - run % size][where].brier_own_a
                    means = league.means[run][where]
                    value = means.brier_present_a if second else means.brier_own_a
                    if present is not None and value is not None:
                        differences.append(present - value)
                corrected = paired_interval(differences, ALPHA / compared / 2)
                rows.append(
                    ContrastRow(
                        part.name,
                        world.name,
                        base,
                        place,
                        setting,
                        second,
                        interval=paired_interval(differences, ALPHA / 2),
                        corrected=corrected,
                        verdict=verdict(corrected),
                    )
                )
    return rows


def _end_errors(part: Part, world: World, leagues: Sequence[_Tested]) -> list[ErrorRow]:
    rows = []
    for run, (base, setting) in enumerate(_runs(part)):
        found = [league.errors[run] for league in leagues]
        rows.append(
            ErrorRow(
                part.name,
                world.name,
                base,
                setting,
                pool=statistics.fmean(error.pool for error in found),
                group=_mean(error.group for error in found),
                offset=_mean(error.offset for error in found),
            )
        )
    return rows


def run_study(parts: Sequence[Part], seed: int, sizes: StudySizes, jobs: int) -> StudyResults:
    """Both phases of every part. The number of jobs changes no result."""
    compared = comparisons_in(parts)
    worlds = [(part, world) for part in parts for world in part.worlds]
    tuning = [
        _Task(world, part.settings, seed, number, sizes.nights)
        for part, world in worlds
        for number in range(sizes.tuning)
    ]
    fits: list[FitRow] = []
    bests: list[BestRow] = []
    fitted = []
    # Each world is summed up as soon as it is done, so that few leagues are in memory.
    tuned = batched(in_processes(_tune, tuning, jobs), sizes.tuning)
    for (part, world), leagues in zip(worlds, tuned, strict=True):
        found, best = _fit(part, world, leagues)
        fits += found
        bests += best
        fitted.append(tuple(row.a for row in found))
    testing = [
        _TestTask(world, part.settings, seed, number, sizes.nights, calibrations, part.look)
        for (part, world), calibrations in zip(worlds, fitted, strict=True)
        for number in range(sizes.tuning, sizes.tuning + sizes.test)
    ]
    scores: list[ScoreRow] = []
    contrasts: list[ContrastRow] = []
    ends: list[ErrorRow] = []
    looks = {}
    tested = batched(in_processes(_test, testing, jobs), sizes.test)
    for (part, world), results in zip(worlds, tested, strict=True):
        scores += _score(part, world, results)
        contrasts += _contrast(part, world, results, compared)
        ends += _end_errors(part, world, results)
        looks[part.name, world.name] = tuple(league.look for league in results)
    return StudyResults(
        seed,
        sizes,
        compared,
        tuple(fits),
        tuple(bests),
        tuple(scores),
        tuple(contrasts),
        tuple(ends),
        looks,
    )
