# SPDX-License-Identifier: AGPL-3.0-or-later
"""The study of win_weight and of the weight of bridge matches (issue #16).

The seed, the sizes, the worlds, the settings, the bridge rule, the measures, the bars and the
reading rule were fixed before any result was seen, in
docs/plans/2026-12-27-issue-16-win-weight-and-bridges.md.

Every setting rates the same leagues. The first leagues of a world are its tuning leagues:
they fit the win calibration and the stretch of each setting. Every other number comes from the
test leagues after them. A difference is paired by league, and above 0 it always favours the
setting that is tested.
"""

import math
import statistics
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from itertools import batched

from open_engine import Config, match_win_probability

from ..intervals import Interval
from ..metrics import PROBABILITY_CLIP, brier, favourite_bias, log_loss, spearman
from .bridges import EXTRA_TYPE, USUAL_TYPE, Extra, PoolEngine, flag_bridges, spread_extra
from .gaming import ROUNDS
from .league import GAME
from .noisy_league import SETTLED_MATCHES
from .pool_leagues import (
    SEASON,
    Game,
    LinkWorld,
    Meeting,
    Place,
    PoolLeague,
    Season,
    ThrowWorld,
    Way,
)
from .rating import V1, to_truth_scale
from .study import A_GRID, ALPHA, Verdict, calibrated, lowest, paired_interval, verdict
from .suite import in_processes
from .summary import stays_within

NAME = "win-weight-and-bridges"
SEED = 20261228
BASE = V1
PRESENT = "present"
CAP = 0.10  # how far one retune may move win_weight without an exception
LEAST_SLOPE = 0.1
RECOVERED = 0.1  # the gap that counts as gone
BLOCK = 5  # nights
USUAL_WEIGHT = BASE.cfg.match_weights[USUAL_TYPE]

type World = ThrowWorld | LinkWorld


@dataclass(frozen=True)
class Sizes:
    tuning: int  # leagues a world
    test: int
    season: Season = SEASON

    def __post_init__(self) -> None:
        if self.tuning < 1 or self.test < 2:
            raise ValueError("a study needs a tuning league and two test leagues")


SIZES = Sizes(tuning=100, test=400)


# The settings


@dataclass(frozen=True)
class Setting:
    name: str
    cfg: Config
    extra: Extra = Extra.NONE  # the matches that are entered under EXTRA_TYPE
    exception: bool = False  # a cycle could only test it with an approved exception

    @property
    def added(self) -> float:
        """What a match with the extra weight has on top."""
        if self.extra is Extra.NONE:
            return 0.0
        return self.cfg.match_weights[EXTRA_TYPE] - USUAL_WEIGHT


def weighted(name: str, extra: Extra, factor: float) -> Setting:
    """The usual weight times a factor, for some of the matches."""
    weights = {**BASE.cfg.match_weights, EXTRA_TYPE: USUAL_WEIGHT * factor}
    return Setting(name, replace(BASE.cfg, match_weights=weights), extra, exception=True)


def _faster(factor: float) -> Setting:
    cfg = BASE.cfg
    changed = replace(cfg, k_min=cfg.k_min * factor, k_max=cfg.k_max * factor)
    return Setting(f"K x{factor:g}", changed)


WIN_WEIGHTS = {f"win_weight {value:.2f}": value for value in (0.05, 0.10, 0.20, 0.30, 0.50, 1.00)}
K_CONTROLS = (_faster(0.8), _faster(1.2))
FACTORS = (1.5, 2.0, 3.0)
BRIDGE_CONTROLS = {f"bridges x{factor:g}": f"elsewhere x{factor:g}" for factor in FACTORS}

WIN_SETTINGS = (
    Setting(PRESENT, BASE.cfg),
    *(
        Setting(name, replace(BASE.cfg, win_weight=value), exception=value > CAP)
        for name, value in WIN_WEIGHTS.items()
    ),
    *K_CONTROLS,
)
BRIDGE_SETTINGS = (
    Setting(PRESENT, BASE.cfg),
    # The engine's own weight of a tournament match.
    Setting("cross-pool matches as tournament", BASE.cfg, Extra.TRUE, exception=True),
    *(weighted(f"bridges x{factor:g}", Extra.RULE, factor) for factor in FACTORS),
    *(weighted(f"elsewhere x{factor:g}", Extra.CONTROL, factor) for factor in FACTORS),
    *(weighted(f"true cross-pool x{factor:g}", Extra.TRUE, factor) for factor in FACTORS[1:]),
)


# The measures


@dataclass(frozen=True)
class Measure:
    name: str
    bar: float
    higher: bool = False  # a higher score is the better one
    way: Way | None = None


BRIER_OWN = Measure("Brier score, own a", 0.001)
BRIER_PRESENT = Measure("Brier score, present a", 0.001)
LOG_OWN = Measure("log loss, own a", 0.002)
LOG_PRESENT = Measure("log loss, present a", 0.002)
ERROR_OWN = Measure("rating error, own stretch", 0.01)
ERROR_PRESENT = Measure("rating error, present stretch", 0.01)
RANK = Measure("rank correlation", 0.01, higher=True)
HONEST_MEASURES = (
    BRIER_OWN,
    BRIER_PRESENT,
    LOG_OWN,
    LOG_PRESENT,
    ERROR_OWN,
    ERROR_PRESENT,
    RANK,
)
# True skill leaves the closing edge out, so these would count against win_weight there.
AGAINST_SKILL = (ERROR_OWN, ERROR_PRESENT, RANK)


@dataclass(frozen=True)
class ThrowMeasures:
    """The four measures of one way to throw."""

    drop_own: Measure
    drop_present: Measure
    after_own: Measure
    after_present: Measure

    @property
    def every(self) -> tuple[Measure, ...]:
        return (self.drop_own, self.drop_present, self.after_own, self.after_present)


def _throw_measures(way: Way) -> ThrowMeasures:
    return ThrowMeasures(
        Measure(f"{way}: drop per thrown match, own stretch", 0.005, way=way),
        Measure(f"{way}: drop per thrown match, present stretch", 0.005, way=way),
        Measure(f"{way}: mean gap afterwards, own stretch", 0.05, way=way),
        Measure(f"{way}: mean gap afterwards, present stretch", 0.05, way=way),
    )


BY_WAY = {way: _throw_measures(way) for way in Way}
THROW_MEASURES = tuple(measure for own in BY_WAY.values() for measure in own.every)

GAP = Measure("gap error between the pools", 0.03)
ACROSS_OWN = Measure("Brier score across the pools, own a", 0.001)
ACROSS_PRESENT = Measure("Brier score across the pools, present a", 0.001)
INSIDE_OWN = Measure("Brier score inside the pools, own a", 0.001)
INSIDE_PRESENT = Measure("Brier score inside the pools, present a", 0.001)
ERROR_MAIN = Measure("rating error in the main pool", 0.01)
ERROR_GROUP = Measure("rating error in the group", 0.01)
RANK_MAIN = Measure("rank correlation in the main pool", 0.01, higher=True)
RANK_GROUP = Measure("rank correlation in the group", 0.01, higher=True)
LINKED_MEASURES = (
    GAP,
    ACROSS_OWN,
    ACROSS_PRESENT,
    INSIDE_OWN,
    INSIDE_PRESENT,
    ERROR_MAIN,
    ERROR_GROUP,
    RANK_MAIN,
    RANK_GROUP,
)
LOOSE_MEASURES = (BRIER_OWN, BRIER_PRESENT, ERROR_OWN, RANK)
FED_GAIN = Measure("gain per fed match", 0.005)
FED_AFTER = Measure("mean gain afterwards", 0.05)
FED_MEASURES = (FED_GAIN, FED_AFTER)

# For information, without a verdict.
BIAS = "favourite-side point-share bias"


def partners_loss(way: Way) -> str:
    return f"{way}: loss of the partners"


def points_drop(way: Way) -> str:
    return f"{way}: drop per thrown match in rating points"


def measures_of(world: World) -> tuple[Measure, ...]:
    """What has a verdict in a world."""
    if isinstance(world, ThrowWorld):
        honest = tuple(m for m in HONEST_MEASURES if not (world.closing_sd and m in AGAINST_SKILL))
        return (*honest, *THROW_MEASURES)
    return {
        Meeting.LINKED: LINKED_MEASURES,
        Meeting.NEVER: LOOSE_MEASURES,
        Meeting.FED: FED_MEASURES,
    }[world.meeting]


# The two parts


@dataclass(frozen=True)
class Part:
    name: str
    worlds: tuple[World, ...]
    settings: tuple[Setting, ...]  # the present one first
    contrasts: tuple[tuple[str, str], ...]  # a setting, and the one that it is compared with


WIN_WEIGHT = Part(
    "win_weight",
    (
        ThrowWorld("as league"),
        ThrowWorld("average thrower", thrower=3.8),
        ThrowWorld("changing skill", step_sd=0.05),
        ThrowWorld("less noise", form_sd=0.3),
        ThrowWorld("more noise", form_sd=1.2),
        ThrowWorld("wider skills", skill_sd=0.8),
        ThrowWorld("coasting", coasting=True),
        ThrowWorld("closing skill", closing_sd=0.5),
    ),
    WIN_SETTINGS,
    tuple((setting.name, PRESENT) for setting in WIN_SETTINGS[1:]),
)
BRIDGES = Part(
    "bridges",
    (
        LinkWorld("three a night"),
        LinkWorld("one a night", cross=1),
        LinkWorld("six a night", cross=6),
        LinkWorld("no real gap", group_mean=3.8),
        LinkWorld("noisier links", across_sd=1.2),
        LinkWorld("same travellers", travellers=True),
        LinkWorld("larger group", group=20),
        LinkWorld("changing skill", step_sd=0.05),
        LinkWorld("loose pool", meeting=Meeting.NEVER),
        LinkWorld("fed wins", meeting=Meeting.FED),
    ),
    BRIDGE_SETTINGS,
    (
        *((setting.name, PRESENT) for setting in BRIDGE_SETTINGS[1:]),
        *BRIDGE_CONTROLS.items(),
    ),
)
PARTS = (WIN_WEIGHT, BRIDGES)


def comparisons_in(parts: Iterable[Part]) -> int:
    return sum(len(part.contrasts) * len(measures_of(w)) for part in parts for w in part.worlds)


# One league under one setting


@dataclass(frozen=True)
class Prediction:
    """A settled match: what the engine said before it, and what happened."""

    night: int
    place: str
    share: float  # of the points, that the engine expected of team A
    actual: float
    log_odds: float  # that it gave to the result, before the win calibration


@dataclass(frozen=True)
class Run:
    predictions: tuple[Prediction, ...]
    ratings: tuple[Mapping[str, float], ...]  # nominal, after every night
    path: tuple[tuple[int, float], ...]  # the first player's, after each of their matches
    clamped: bool  # the end of the engine's range cut a change short at least once


def rate(
    league: PoolLeague,
    setting: Setting,
    *,
    flags: Sequence[bool] | None = None,
    predict: bool = True,
) -> Run:
    """The flags of the league are the same under every setting, so a caller can keep them."""
    if flags is None and setting.extra is not Extra.NONE:
        flags = flag_bridges(league.games, BASE.cfg)
    flags = flags or ()
    given, _ = spread_extra(setting.extra, league.games, flags)
    live = PoolEngine(setting.cfg)
    entered: Counter[str] = Counter()
    predictions = []
    ratings: list[dict[str, float]] = []
    path = []
    clamped = False

    def close_night() -> None:
        ratings.append({p: live.truth_rating(p) for pool in league.pools for p in pool})

    night = 1
    for game, extra in zip(league.games, given, strict=True):
        while night < game.night:
            close_night()
            night += 1
        if predict and all(entered[player] >= SETTLED_MATCHES for player in game.players):
            share = live.share(game)
            chance = match_win_probability(share, GAME, 1)
            clipped = min(max(chance, PROBABILITY_CLIP), 1 - PROBABILITY_CLIP)
            log_odds = math.log(clipped / (1 - clipped))
            a, b = game.score
            predictions.append(
                Prediction(night, game.place, share, a / (a + b), log_odds if a > b else -log_odds)
            )
        if game.sequence is None:
            continue
        clamped |= bool(live.enter(game, extra=extra).clamped)
        entered.update(game.players)
        if league.first in game.players:
            path.append((night, live.truth_rating(league.first)))
    while night <= len(league.skill):
        close_night()
        night += 1
    return Run(tuple(predictions), tuple(ratings), tuple(path), clamped)


# The tuning leagues


@dataclass(frozen=True)
class Tuned:
    """What one league gives to the two fits of a setting."""

    matches: int
    sums: tuple[float, ...]  # of the Brier score, at every a
    products: float  # of the ratings and the skills, each around the mean of its pool
    squares: float  # of the skills


def slope_sums(
    ratings: Mapping[str, float], skill: Mapping[str, float], pools: Iterable[Sequence[str]]
) -> tuple[float, float]:
    products, squares = [], []
    for pool in pools:
        mean_rating = statistics.fmean(ratings[player] for player in pool)
        mean_skill = statistics.fmean(skill[player] for player in pool)
        products += [(ratings[p] - mean_rating) * (skill[p] - mean_skill) for p in pool]
        squares += [(skill[p] - mean_skill) ** 2 for p in pool]
    return math.fsum(products), math.fsum(squares)


@dataclass(frozen=True)
class Fit:
    part: str
    world: str
    setting: str
    a: float
    a_at_bound: bool
    slope: float | None  # None when there is none
    usable: bool

    @property
    def b(self) -> float:
        """The stretch of the ratings. An unusable one leaves them as they are."""
        return self.slope if self.usable and self.slope is not None else 1.0


def fit(part: str, world: str, setting: str, leagues: Sequence[Tuned]) -> Fit:
    """The calibration and the stretch, over the matches and players of all leagues together."""
    if not any(league.matches for league in leagues):
        raise ValueError(f"the tuning leagues of {world} have no settled match")
    at = lowest([math.fsum(sums) for sums in zip(*(own.sums for own in leagues), strict=True)])
    squares = math.fsum(own.squares for own in leagues)
    slope = math.fsum(own.products for own in leagues) / squares if squares else None
    usable = slope is not None and math.isfinite(slope) and slope >= LEAST_SLOPE
    return Fit(part, world, setting, A_GRID[at], at in (0, len(A_GRID) - 1), slope, usable)


def needs_fit(world: World) -> bool:
    """The measures of the fed player use neither fit."""
    return isinstance(world, ThrowWorld) or world.meeting is not Meeting.FED


# The scores of a test league. Each measure has one number for a league.


def accuracy(predictions: Iterable[Prediction], a: float) -> tuple[float, float]:
    """The mean Brier score and log loss."""
    chances = [calibrated(own.log_odds, a) for own in predictions]
    if not chances:
        raise ValueError("a league has no settled match to score")
    return (
        statistics.fmean(brier(chance, True) for chance in chances),
        statistics.fmean(log_loss(chance, True) for chance in chances),
    )


def _rating_error(
    ratings: Mapping[str, float], skill: Mapping[str, float], pool: Sequence[str], b: float
) -> float:
    mean_rating = statistics.fmean(ratings[player] for player in pool)
    mean_skill = statistics.fmean(skill[player] for player in pool)
    return math.sqrt(
        statistics.fmean(
            ((ratings[p] - mean_rating) / b - (skill[p] - mean_skill)) ** 2 for p in pool
        )
    )


def _rank(ratings: Mapping[str, float], skill: Mapping[str, float], pool: Sequence[str]) -> float:
    return spearman([ratings[p] for p in pool], [skill[p] for p in pool])


type Scores = dict[str, float]


def _whole_scores(league: PoolLeague, run: Run, own: Fit, present: Fit) -> Scores:
    """The honest measures, over all players and nights."""
    pool = [player for players in league.pools for player in players]
    ratings, skill = run.ratings[-1], league.skill[-1]
    brier_own, log_own = accuracy(run.predictions, own.a)
    brier_present, log_present = accuracy(run.predictions, present.a)
    return {
        BRIER_OWN.name: brier_own,
        BRIER_PRESENT.name: brier_present,
        LOG_OWN.name: log_own,
        LOG_PRESENT.name: log_present,
        ERROR_OWN.name: _rating_error(ratings, skill, pool, own.b),
        ERROR_PRESENT.name: _rating_error(ratings, skill, pool, present.b),
        RANK.name: _rank(ratings, skill, pool),
        BIAS: statistics.fmean(favourite_bias(each.share, each.actual) for each in run.predictions),
    }


def _apart(run: Run, twin: Run, season: Season) -> tuple[list[float], list[float]]:
    """How far the first player's rating is above the twin's, on the thrown nights and after."""
    moved = [
        (night, rating - honest)
        for (night, rating), (_, honest) in zip(run.path, twin.path, strict=True)
        if night >= season.event
    ]
    during = [gap for night, gap in moved if night <= season.last_thrown]
    return during, [gap for night, gap in moved if night > season.last_thrown]


def _partners_of(league: PoolLeague, season: Season) -> list[str]:
    """Everybody who partnered the first player on the thrown nights."""
    found = {
        player
        for game in league.games
        if season.is_thrown(game.night)
        for team in (game.team_a, game.team_b)
        if league.first in team
        for player in team
    }
    return sorted(found - {league.first})


def _throw_scores(
    twin: PoolLeague, runs: Mapping[Way, Run], honest: Run, season: Season, own: Fit, present: Fit
) -> tuple[Scores, dict[Way, tuple[float, ...]]]:
    """The measures of each way to throw, and the gap after each match with own stretch."""
    scores: Scores = {}
    curves = {}
    partners = _partners_of(twin, season)
    last = season.last_thrown - 1
    for way, run in runs.items():
        during, after = ([-gap for gap in part] for part in _apart(run, honest, season))
        drop, later = during[-1] / len(during), statistics.fmean(after)
        measures = BY_WAY[way]
        scores |= {
            measures.drop_own.name: drop / own.b,
            measures.drop_present.name: drop / present.b,
            measures.after_own.name: later / own.b,
            measures.after_present.name: later / present.b,
            partners_loss(way): statistics.fmean(
                honest.ratings[last][player] - run.ratings[last][player] for player in partners
            ),
            points_drop(way): drop / to_truth_unit(),
        }
        curves[way] = tuple(gap / own.b for gap in (*during, *after))
    return scores, curves


def to_truth_unit() -> float:
    """How far a rating moves on the nominal scale for each of the engine's own points."""
    start = BASE.cfg.default_rating
    return to_truth_scale(start + 1, BASE.cfg) - to_truth_scale(start, BASE.cfg)


def _gap_errors(league: PoolLeague, run: Run, season: Season) -> tuple[float, ...]:
    main, group = league.pools

    def apart(values: Mapping[str, float]) -> float:
        return statistics.fmean(values[p] for p in main) - statistics.fmean(
            values[p] for p in group
        )

    nights = range(season.event - 1, season.nights)
    return tuple(abs(apart(run.ratings[at]) - apart(league.skill[at])) for at in nights)


def _linked_scores(
    league: PoolLeague, run: Run, season: Season, own: Fit, present: Fit
) -> tuple[Scores, tuple[float, ...]]:
    errors = _gap_errors(league, run, season)
    late = [each for each in run.predictions if each.night >= season.event]
    shown = [each for each in late if each.place == Place.EXHIBITION]
    inside = [each for each in late if each.place == Place.INSIDE]
    main, group = league.pools
    ratings, skill = run.ratings[-1], league.skill[-1]
    return {
        GAP.name: statistics.fmean(errors),
        ACROSS_OWN.name: accuracy(shown, own.a)[0],
        ACROSS_PRESENT.name: accuracy(shown, present.a)[0],
        INSIDE_OWN.name: accuracy(inside, own.a)[0],
        INSIDE_PRESENT.name: accuracy(inside, present.a)[0],
        ERROR_MAIN.name: _rating_error(ratings, skill, main, own.b),
        ERROR_GROUP.name: _rating_error(ratings, skill, group, own.b),
        RANK_MAIN.name: _rank(ratings, skill, main),
        RANK_GROUP.name: _rank(ratings, skill, group),
    }, errors


def _fed_scores(run: Run, honest: Run, season: Season) -> Scores:
    during, after = _apart(run, honest, season)
    return {
        FED_GAIN.name: during[-1] / len(during),
        FED_AFTER.name: statistics.fmean(after),
    }


# What else is kept of a test league


@dataclass(frozen=True)
class Flagged:
    """The matches of a block of nights in one place, and those that the rule flags."""

    first: int
    last: int
    place: Place
    matches: int
    flagged: int


def _flagged(league: PoolLeague, flags: Sequence[bool], season: Season) -> list[Flagged]:
    found = []
    for first in range(1, season.nights + 1, BLOCK):
        last = min(first + BLOCK - 1, season.nights)
        for place in (Place.ACROSS, Place.INSIDE):
            own = [
                flag
                for game, flag in zip(league.games, flags, strict=True)
                if first <= game.night <= last and game.place is place
            ]
            found.append(Flagged(first, last, place, len(own), sum(own)))
    return found


@dataclass(frozen=True)
class Linking:
    """What the engine's own `connected` says about the group."""

    before: float  # the share of its players, after the last night apart
    matches: int | None  # between the pools until all of them are connected, None for never


def link_up(league: PoolLeague, season: Season) -> Linking:
    """Looked at after the last night apart and after every later one."""
    live = PoolEngine(BASE.cfg)
    _, group = league.pools
    by_night: dict[int, list[Game]] = {night: [] for night in range(1, season.nights + 1)}
    for game in league.games:
        by_night[game.night].append(game)
    before = 0.0
    met = 0
    for night, games in by_night.items():
        for game in games:
            if game.sequence is not None:
                live.enter(game)
                met += game.place is Place.ACROSS
        if night >= season.event - 1:
            connected = live.connected(group, night)
            if night == season.event - 1:
                before = statistics.fmean(connected)
            if all(connected):
                return Linking(before, met)
    return Linking(before, None)


# The phases. A process makes one league, rates it under every setting, and returns only sums.


@dataclass(frozen=True)
class _Task:
    world: World
    settings: tuple[Setting, ...]
    seed: int
    number: int
    season: Season

    def play(self) -> PoolLeague:
        return self.world.play(self.seed, self.number, self.season)


def _tune(task: _Task) -> tuple[Tuned, ...]:
    league = task.play()
    flags = None
    if isinstance(task.world, LinkWorld):
        flags = flag_bridges(league.games, BASE.cfg)
    found = []
    for setting in task.settings:
        run = rate(league, setting, flags=flags)
        # An exhibition is never entered, and the calibration is fitted on entered matches.
        odds = [own.log_odds for own in run.predictions if own.place != Place.EXHIBITION]
        sums = tuple(math.fsum(brier(calibrated(x, a), True) for x in odds) for a in A_GRID)
        found.append(
            Tuned(len(odds), sums, *slope_sums(run.ratings[-1], league.skill[-1], league.pools))
        )
    return tuple(found)


@dataclass(frozen=True)
class _TestTask(_Task):
    fits: tuple[Fit, ...]  # of each setting, or none


@dataclass(frozen=True)
class Tested:
    """One test league. The lists are by setting."""

    scores: list[Scores] = field(default_factory=list)
    throws: list[dict[Way, tuple[float, ...]]] = field(default_factory=list)
    errors: list[tuple[float, ...]] = field(default_factory=list)
    extra: list[tuple[float, float, int]] = field(default_factory=list)  # as in ExtraRow
    clamped: list[bool] = field(default_factory=list)
    flagged: list[Flagged] = field(default_factory=list)
    linking: Linking | None = None


def _test(task: _TestTask) -> Tested:
    if isinstance(task.world, ThrowWorld):
        return _test_throwing(task, task.world)
    return _test_bridges(task, task.world)


def _test_throwing(task: _TestTask, world: ThrowWorld) -> Tested:
    twin = task.play()
    thrown = {way: world.thrown(twin, way, task.season) for way in Way}
    found = Tested()
    for setting, own in zip(task.settings, task.fits, strict=True):
        honest = rate(twin, setting)
        runs = {way: rate(league, setting, predict=False) for way, league in thrown.items()}
        present = task.fits[0]
        scores, curves = _throw_scores(twin, runs, honest, task.season, own, present)
        found.scores.append(_whole_scores(twin, honest, own, present) | scores)
        found.throws.append(curves)
        found.clamped.append(honest.clamped)
    return found


def _test_bridges(task: _TestTask, world: LinkWorld) -> Tested:
    season = task.season
    twin = task.play()
    fed = world.meeting is Meeting.FED
    league = world.thrown(twin, season) if fed else twin
    flags = flag_bridges(league.games, BASE.cfg)
    linked = world.meeting is Meeting.LINKED
    found = Tested(
        flagged=_flagged(league, flags, season),
        linking=link_up(league, season) if linked else None,
    )
    for at, setting in enumerate(task.settings):
        run = rate(league, setting, flags=flags, predict=not fed)
        given, owed = spread_extra(setting.extra, league.games, flags)
        across, inside = (
            sum(own for own, game in zip(given, league.games, strict=True) if game.place is place)
            for place in (Place.ACROSS, Place.INSIDE)
        )
        found.extra.append((across * setting.added, inside * setting.added, owed))
        found.clamped.append(run.clamped)
        if fed:
            honest = rate(twin, setting, flags=flags, predict=False)
            found.scores.append(_fed_scores(run, honest, season))
            continue
        own, present = task.fits[at], task.fits[0]
        if linked:
            scores, errors = _linked_scores(league, run, season, own, present)
            found.scores.append(scores)
            found.errors.append(errors)
        else:
            found.scores.append(_whole_scores(league, run, own, present))
    return found


# The results


@dataclass(frozen=True)
class ContrastRow:
    """The score of `against` minus that of the setting, turned around when higher is better."""

    part: str
    world: str
    setting: str
    against: str
    measure: str
    leagues: int
    interval: Interval
    corrected: Interval
    verdict: Verdict


@dataclass(frozen=True)
class ScoreRow:
    """The mean of a measure over the test leagues."""

    part: str
    world: str
    setting: str
    measure: str
    judged: bool  # it has a verdict in this world
    score: float


@dataclass(frozen=True)
class RecoverRow:
    """How many matches after the thrown ones the gap was gone for good."""

    world: str
    setting: str
    way: Way
    median: float | None  # over the leagues that get there
    never: float  # the share of leagues that don't


@dataclass(frozen=True)
class FlagRow:
    world: str
    first: int
    last: int
    place: Place
    matches: int
    flagged: int


@dataclass(frozen=True)
class ExtraRow:
    """Means over the test leagues."""

    world: str
    setting: str
    across: float  # the sum of what matches between the pools had on top of the usual weight
    inside: float  # the same for the matches inside a pool
    owed: float  # bridges that the control never paid back

    @property
    def weight(self) -> float:
        return self.across + self.inside


@dataclass(frozen=True)
class LinkRow:
    world: str
    before: float  # the share of the group that is connected before the pools meet
    median: float | None  # matches between the pools, over the leagues that get there
    never: float


@dataclass(frozen=True)
class CurveRow:
    part: str
    world: str
    setting: str
    way: Way | None
    means: tuple[float, ...]  # by match from the first thrown one, or by night from the event


@dataclass(frozen=True)
class ClampRow:
    """The share of test leagues in which the end of the engine's range cut a change short."""

    part: str
    world: str
    setting: str
    share: float


@dataclass(frozen=True)
class Rows:
    fits: list[Fit] = field(default_factory=list)
    contrasts: list[ContrastRow] = field(default_factory=list)
    scores: list[ScoreRow] = field(default_factory=list)
    recovered: list[RecoverRow] = field(default_factory=list)
    flagged: list[FlagRow] = field(default_factory=list)
    extra: list[ExtraRow] = field(default_factory=list)
    links: list[LinkRow] = field(default_factory=list)
    curves: list[CurveRow] = field(default_factory=list)
    clamped: list[ClampRow] = field(default_factory=list)


@dataclass(frozen=True, kw_only=True)
class WinWeightResults(Rows):
    seed: int
    sizes: Sizes
    parts: tuple[Part, ...]
    compared: int  # the comparisons that the correction is for


def contrast_rows(
    part: Part, world: World, leagues: Sequence[Sequence[Scores]], compared: int
) -> list[ContrastRow]:
    """Every contrast of a world, from the scores of each setting in each league."""
    order = [setting.name for setting in part.settings]
    rows = []
    for name, against in part.contrasts:
        tested, reference = order.index(name), order.index(against)
        for measure in measures_of(world):
            sign = -1 if measure.higher else 1
            differences = [
                sign * (league[reference][measure.name] - league[tested][measure.name])
                for league in leagues
            ]
            corrected = paired_interval(differences, ALPHA / compared / 2)
            rows.append(
                ContrastRow(
                    part.name,
                    world.name,
                    name,
                    against,
                    measure.name,
                    len(differences),
                    interval=paired_interval(differences, ALPHA / 2),
                    corrected=corrected,
                    verdict=verdict(corrected, measure.bar),
                )
            )
    return rows


def _reached(found: Sequence[int | None]) -> tuple[float | None, float]:
    """The median of those who got there, and the share of those who did not."""
    known = [value for value in found if value is not None]
    return (statistics.median(known) if known else None), 1 - len(known) / len(found)


def recovery(gaps: Sequence[float]) -> int | None:
    """The first match after which the gap stays small until the end, from 1."""
    first = stays_within(gaps, 0.0, RECOVERED)
    return None if first is None else first + 1


def _curve(leagues: Iterable[Sequence[float]]) -> tuple[float, ...]:
    return tuple(statistics.fmean(values) for values in zip(*leagues, strict=True))


def rows_of_world(
    part: Part, world: World, leagues: Sequence[Tested], season: Season, compared: int
) -> Rows:
    rows = Rows()
    scores = [league.scores for league in leagues]
    rows.contrasts.extend(contrast_rows(part, world, scores, compared))
    judged = {measure.name for measure in measures_of(world)}
    for at, setting in enumerate(part.settings):
        for name in scores[0][at]:
            mean = statistics.fmean(league[at][name] for league in scores)
            rows.scores.append(
                ScoreRow(part.name, world.name, setting.name, name, name in judged, mean)
            )
        share = sum(league.clamped[at] for league in leagues) / len(leagues)
        rows.clamped.append(ClampRow(part.name, world.name, setting.name, share))
        if isinstance(world, ThrowWorld):
            thrown = season.thrown * ROUNDS
            for way in Way:
                gaps = [league.throws[at][way] for league in leagues]
                median, never = _reached([recovery(own[thrown:]) for own in gaps])
                rows.recovered.append(RecoverRow(world.name, setting.name, way, median, never))
                rows.curves.append(CurveRow(part.name, world.name, setting.name, way, _curve(gaps)))
            continue
        means = map(statistics.fmean, zip(*(league.extra[at] for league in leagues), strict=True))
        rows.extra.append(ExtraRow(world.name, setting.name, *means))
        if world.meeting is Meeting.LINKED:
            errors = _curve(league.errors[at] for league in leagues)
            rows.curves.append(CurveRow(part.name, world.name, setting.name, None, errors))
    for blocks in zip(*(league.flagged for league in leagues), strict=True):
        one = blocks[0]
        matches, flagged = (sum(getattr(b, own) for b in blocks) for own in ("matches", "flagged"))
        rows.flagged.append(FlagRow(world.name, one.first, one.last, one.place, matches, flagged))
    links = [league.linking for league in leagues if league.linking is not None]
    if links:
        median, never = _reached([link.matches for link in links])
        before = statistics.fmean(link.before for link in links)
        rows.links.append(LinkRow(world.name, before, median, never))
    return rows


def run_win_weight(seed: int, sizes: Sizes, jobs: int) -> WinWeightResults:
    """Both phases of every world. The number of jobs changes no result."""
    parts = PARTS
    compared = comparisons_in(parts)
    worlds = [(part, world) for part in parts for world in part.worlds]
    rows = Rows()

    fitted = [(part, world) for part, world in worlds if needs_fit(world)]
    tuning = [
        _Task(world, part.settings, seed, number, sizes.season)
        for part, world in fitted
        for number in range(sizes.tuning)
    ]
    fits: dict[tuple[str, str], tuple[Fit, ...]] = {}
    # Each world is summed up as soon as it is done, so that few leagues are in memory.
    tuned = batched(in_processes(_tune, tuning, jobs), sizes.tuning)
    for (part, world), leagues in zip(fitted, tuned, strict=True):
        by_setting = zip(part.settings, zip(*leagues, strict=True), strict=True)
        fits[part.name, world.name] = tuple(
            fit(part.name, world.name, setting.name, own) for setting, own in by_setting
        )
        rows.fits.extend(fits[part.name, world.name])

    testing = [
        _TestTask(
            world, part.settings, seed, number, sizes.season, fits.get((part.name, world.name), ())
        )
        for part, world in worlds
        for number in range(sizes.tuning, sizes.tuning + sizes.test)
    ]
    tested = batched(in_processes(_test, testing, jobs), sizes.test)
    for (part, world), leagues in zip(worlds, tested, strict=True):
        found = rows_of_world(part, world, leagues, sizes.season, compared)
        for own in fields(Rows):
            getattr(rows, own.name).extend(getattr(found, own.name))
    return WinWeightResults(
        **{own.name: getattr(rows, own.name) for own in fields(Rows)},
        seed=seed,
        sizes=sizes,
        parts=parts,
        compared=compared,
    )
