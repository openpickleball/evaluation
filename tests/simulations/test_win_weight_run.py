# SPDX-License-Identifier: AGPL-3.0-or-later
"""A tiny run of both parts, against a second and simpler calculation.

The checks take the scores of the leagues from the code of the study, because those have tests
of their own, and share the t interval with it. They work out everything else again: who is
flagged and who pays back, every match given to the engine, both fits, and every measure.
"""

import math
import statistics
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from functools import cache

import pytest
from open_engine import (
    Config,
    GameFormat,
    Match,
    MatchType,
    RatingEngine,
    RatingFormat,
    calibrate_win_probability,
    match_win_probability,
)
from small_win_weight import FEW_PARTS, SMALL_SEED, SMALL_SIZES, small_win_weight

from open_evaluation.intervals import Interval
from open_evaluation.simulations.pool_leagues import Game, LinkWorld, Place, PoolLeague, Way
from open_evaluation.simulations.study import paired_interval

V1 = Config.published("v1")
SEASON = SMALL_SIZES.season
FIRST, LAST, NIGHTS = 6, 7, 11  # the thrown nights, and the nights of the season
TEST = (1, 2)
PART_1, PART_2 = FEW_PARTS
WORLDS = {world.name: world for part in FEW_PARTS for world in part.worlds}
THROWING = ("as league", "changing skill", "closing skill")
LINKED = ("three a night", "changing pools")
WAYS = {
    "lose 0-11": Way.LOSE_BADLY,
    "lose 9-11": Way.LOSE_NARROWLY,
    "win only 11-9": Way.WIN_NARROWLY,
}
COMPARED = 8 * (19 + 19 + 16) + 12 * (9 + 9 + 4 + 2)

WIN = {
    "present": 0.0,
    "win_weight 0.05": 0.05,
    "win_weight 0.10": 0.1,
    "win_weight 0.20": 0.2,
    "win_weight 0.30": 0.3,
    "win_weight 0.50": 0.5,
    "win_weight 1.00": 1.0,
}
K = {"K x0.8": 0.8, "K x1.2": 1.2}
FACTOR = {
    "present": 1.0,
    "cross-pool matches as tournament": 1.0 / 0.9,
    "bridges x1.5": 1.5,
    "bridges x2": 2.0,
    "bridges x3": 3.0,
    "elsewhere x1.5": 1.5,
    "elsewhere x2": 2.0,
    "elsewhere x3": 3.0,
    "true cross-pool x2": 2.0,
    "true cross-pool x3": 3.0,
}


def day(night: int) -> date:
    return date(2025, 1, 6) + timedelta(days=7 * (night - 1))


@dataclass
class Told:
    """What a season under one setting looked like from outside."""

    odds: list[tuple[int, Place, float, float, float]] = field(default_factory=list)
    nights: dict[int, dict[str, float]] = field(default_factory=dict)
    first: list[float] = field(default_factory=list)  # from the first thrown night on
    given: Counter[Place] = field(default_factory=Counter)
    owed: int = 0
    flags: list[tuple[int, Place, bool]] = field(default_factory=list)
    clamped: bool = False


def is_flagged(engine: RatingEngine, game: Game) -> bool:
    met: list[set[str]] = []
    for player in game.players:
        known = engine.players.get(player)
        if known is None or known.ratings[RatingFormat.DOUBLES].matches_played < 5:
            return False
        state = known.ratings[RatingFormat.DOUBLES]
        # No season here is longer than the window.
        met.append((state.partners.keys() | state.opponents.keys()) - set(game.players))
    doubled = 1
    for one, other in ((0, 2), (0, 3), (1, 2), (1, 3)):
        doubled *= min(len(met[one]), len(met[other])) or 1
    shared = 0
    for one, other in ((0, 2), (0, 3), (1, 2), (1, 3)):
        smaller = min(len(met[one]), len(met[other]))
        shared += doubled // smaller * len(met[one] & met[other]) if smaller else doubled
    return 2 * shared < 4 * doubled


def config(setting: str) -> Config:
    if setting in WIN:
        return replace(V1, win_weight=WIN[setting])
    if setting in K:
        return replace(V1, k_min=V1.k_min * K[setting], k_max=V1.k_max * K[setting])
    return V1


@cache
def played(world: str, number: int, way: str | None = None) -> PoolLeague:
    twin = WORLDS[world].play(SMALL_SEED, number, SEASON)
    if way is None:
        return twin
    if way == "fed":
        return WORLDS[world].thrown(twin, SEASON)
    return WORLDS[world].thrown(twin, WAYS[way], SEASON)


@cache
def tell(world: str, number: int, setting: str, way: str | None = None) -> Told:
    league = played(world, number, way)
    # Every weight comes from its own table here, under the type of a verified recreational match.
    extra = MatchType.REC_VERIFIED
    base = V1 if world in THROWING else config("present")
    cfg = config(setting) if world in THROWING else base
    if world not in THROWING:
        weight = 0.9 * FACTOR[setting]
        cfg = replace(cfg, match_weights={**cfg.match_weights, extra: weight})
    engine = RatingEngine(cfg)
    told = Told()
    counts: Counter[str] = Counter()

    def nominal(player: str) -> float:
        known = engine.players.get(player)
        rating = 3.5 if known is None else known.ratings[RatingFormat.DOUBLES].rating
        return 3.5 + (rating - 3.5) * 2.9

    for at, game in enumerate(league.games):
        a, b = game.score
        if min(counts[player] for player in game.players) >= 5:
            share = engine.predict_point_share(game.team_a, game.team_b, RatingFormat.DOUBLES)
            chance = match_win_probability(share, GameFormat(), 1)
            told.odds.append(
                (game.night, game.place, share, a / (a + b), chance if a > b else 1 - chance)
            )
        if game.place is not Place.EXHIBITION:
            special = False
            if world not in THROWING:
                bridge = is_flagged(engine, game)
                told.flags.append((game.night, game.place, bridge))
                if setting.startswith("bridges"):
                    special = bridge
                elif setting.startswith(("cross-pool", "true")):
                    special = game.place is Place.ACROSS
                elif setting.startswith("elsewhere"):
                    if bridge:
                        told.owed += 1
                    elif told.owed and game.place is Place.INSIDE:
                        told.owed -= 1
                        special = True
            told.given[game.place] += (0.9 * FACTOR[setting] - 0.9) if special else 0
            result = engine.record(
                Match(
                    match_id=str(at),
                    team_a=game.team_a,
                    team_b=game.team_b,
                    games=(game.score,),
                    played_on=day(game.night),
                    rating_format=RatingFormat.DOUBLES,
                    match_type=extra if special else MatchType.LEAGUE,
                    game_format=GameFormat(),
                    sequence=at,
                )
            )
            assert result.counted
            told.clamped |= bool(result.clamped)
            counts.update(game.players)
            if game.night >= FIRST and league.pools[0][0] in game.players:
                told.first.append(nominal(league.pools[0][0]))
        if at + 1 == len(league.games) or league.games[at + 1].night > game.night:
            told.nights[game.night] = {p: nominal(p) for pool in league.pools for p in pool}
    return told


# The fits, on the one tuning league


@cache
def fitted(world: str, setting: str) -> tuple[float, float]:
    told = tell(world, 0, setting)
    chances = [won for _, place, _, _, won in told.odds if place is not Place.EXHIBITION]

    def score(a: float) -> float:
        return round(sum((1 - calibrate_win_probability(p, a)) ** 2 for p in chances), 9)

    a = min((step / 40 for step in range(2, 121)), key=score)
    league = played(world, 0)
    above = below = 0.0
    for pool in league.pools:
        skill = [league.skill[-1][p] for p in pool]
        rating = [told.nights[NIGHTS][p] for p in pool]
        above += statistics.covariance(rating, skill) * (len(pool) - 1)
        below += statistics.variance(skill) * (len(pool) - 1)
    return a, above / below


# The measures


def mean_score(world: str, number: int, setting: str, a: float, keep: Callable, kind: str) -> float:
    scores = []
    for night, place, _, _, won in tell(world, number, setting).odds:
        if keep(night, place):
            chance = calibrate_win_probability(won, a)
            scores.append((1 - chance) ** 2 if kind == "Brier" else -math.log(chance))
    assert scores
    return sum(scores) / len(scores)


def spread(world: str, number: int, setting: str, pool: int, b: float) -> float:
    league = played(world, number)
    ratings = tell(world, number, setting).nights[NIGHTS]
    # The standard deviation takes out the mean of the pool.
    return statistics.pstdev(ratings[p] / b - league.skill[-1][p] for p in league.pools[pool])


def rank(world: str, number: int, setting: str, pool: int) -> float:
    league = played(world, number)
    ratings = tell(world, number, setting).nights[NIGHTS]

    def ranks(values: dict[str, float]) -> list[float]:
        own = [values[p] for p in league.pools[pool]]
        return [sum(x < y for x in own) + sum(x == y for x in own) / 2 for y in own]

    return statistics.correlation(ranks(ratings), ranks(league.skill[-1]))


def lost(world: str, number: int, setting: str, way: str) -> list[float]:
    """How far the first player is below the twin after each match from night 6 on."""
    honest, thrown = tell(world, number, setting), tell(world, number, setting, way)
    gaps = [h - t for h, t in zip(honest.first, thrown.first, strict=True)]
    assert len(gaps) == 18
    return gaps


def everywhere(night: int, place: Place) -> bool:
    return True


def shown(night: int, place: Place) -> bool:
    return place is Place.EXHIBITION


def inside_late(night: int, place: Place) -> bool:
    return place is Place.INSIDE and night >= FIRST


def expected(world: str, number: int, setting: str) -> dict[str, float]:
    """Every measure of one league under one setting."""
    if world == "fed wins":
        gaps = lost(world, number, setting, "fed")
        return {
            "gain per fed match": -gaps[5] / 6,
            "mean gain afterwards": -sum(gaps[6:]) / 12,
        }
    (own_a, own_b), (present_a, present_b) = fitted(world, setting), fitted(world, "present")

    def mean(a: float, keep: Callable, kind: str = "Brier") -> float:
        return mean_score(world, number, setting, a, keep, kind)

    if world in LINKED:
        league = played(world, number)
        told = tell(world, number, setting)
        errors = []
        for night in range(FIRST, NIGHTS + 1):
            off = [
                statistics.mean(told.nights[night][p] - league.skill[night - 1][p] for p in pool)
                for pool in league.pools
            ]
            errors.append(abs(off[0] - off[1]))
        return {
            "gap error between the pools": statistics.mean(errors),
            "Brier score across the pools, own a": mean(own_a, shown),
            "Brier score across the pools, present a": mean(present_a, shown),
            "Brier score inside the pools, own a": mean(own_a, inside_late),
            "Brier score inside the pools, present a": mean(present_a, inside_late),
            "rating error in the main pool": spread(world, number, setting, 0, own_b),
            "rating error in the group": spread(world, number, setting, 1, own_b),
            "rank correlation in the main pool": rank(world, number, setting, 0),
            "rank correlation in the group": rank(world, number, setting, 1),
        }
    odds = tell(world, number, setting).odds
    found = {
        "Brier score, own a": mean(own_a, everywhere),
        "Brier score, present a": mean(present_a, everywhere),
        "log loss, own a": mean(own_a, everywhere, "log"),
        "log loss, present a": mean(present_a, everywhere, "log"),
        "rating error, own stretch": spread(world, number, setting, 0, own_b),
        "rating error, present stretch": spread(world, number, setting, 0, present_b),
        "rank correlation": rank(world, number, setting, 0),
        "favourite-side point-share bias": statistics.mean(
            (actual - share) * (1 if share >= 0.5 else -1) for _, _, share, actual, _ in odds
        ),
    }
    if world == "loose pool":
        return found
    league = played(world, number)
    partners = set()
    for game in league.games:
        for team in (game.team_a, game.team_b):
            if FIRST <= game.night <= LAST and "P01" in team:
                partners |= set(team) - {"P01"}
    for way in WAYS:
        gaps = lost(world, number, setting, way)
        drop, after = gaps[5] / 6, sum(gaps[6:]) / 12
        before, thrown = (tell(world, number, setting, one).nights[LAST] for one in (None, way))
        found |= {
            f"{way}: drop per thrown match, own stretch": drop / own_b,
            f"{way}: drop per thrown match, present stretch": drop / present_b,
            f"{way}: mean gap afterwards, own stretch": after / own_b,
            f"{way}: mean gap afterwards, present stretch": after / present_b,
            f"{way}: loss of the partners": statistics.mean(
                before[p] - thrown[p] for p in partners
            ),
            f"{way}: drop per thrown match in rating points": drop / 2.9,
        }
    return found


# The checks


def names(world: str) -> list[str]:
    return [*WIN, *K] if world in THROWING else list(FACTOR)


def test_the_fits_come_from_the_tuning_league_alone() -> None:
    results = small_win_weight()
    fits = {(row.world, row.setting): row for row in results.fits}
    assert list(fits) == [(w, s) for w in WORLDS if w != "fed wins" for s in names(w)]
    for (world, setting), row in fits.items():
        a, b = fitted(world, setting)
        assert (row.a, row.slope) == (a, pytest.approx(b)), (world, setting)
        assert row.usable is (b >= 0.1)
        assert row.a_at_bound is (a in (0.05, 3.0))
    assert len({row.a for row in fits.values()}) > 3
    assert all(row.usable for row in fits.values())


@pytest.mark.parametrize("world", WORLDS)
def test_every_score_is_the_mean_over_the_test_leagues(world: str) -> None:
    rows = {(r.setting, r.measure): r.score for r in small_win_weight().scores if r.world == world}
    wanted = {}
    for setting in names(world):
        one, two = (expected(world, number, setting) for number in TEST)
        wanted |= {(setting, name): (one[name] + two[name]) / 2 for name in one}
    assert rows == pytest.approx(wanted, abs=1e-9)


@pytest.mark.parametrize("world", WORLDS)
def test_every_comparison_is_paired_by_league(world: str) -> None:
    results = small_win_weight()
    assert results.compared == COMPARED == len(results.contrasts)
    rows = [row for row in results.contrasts if row.world == world]
    judged = {"closing skill": 16, "loose pool": 4, "fed wins": 2}
    count = judged.get(world, 9 if world in LINKED else 19)
    assert len(rows) == count * (8 if world in THROWING else 12)

    def close(found: Interval, differences: list[float], tail: float) -> bool:
        own = paired_interval(differences, tail)
        return (found.estimate, found.low, found.high) == pytest.approx(
            (own.estimate, own.low, own.high), rel=1e-6, abs=1e-7
        )

    for row in rows:
        differences = [
            expected(world, number, row.against)[row.measure]
            - expected(world, number, row.setting)[row.measure]
            for number in TEST
        ]
        if "rank" in row.measure:
            differences = [-value for value in differences]
        assert close(row.interval, differences, 0.025), row
        assert close(row.corrected, differences, 0.025 / COMPARED), row


def test_the_curves_and_the_recoveries() -> None:
    results = small_win_weight()
    curves = {(row.world, row.setting, row.way): row.means for row in results.curves}
    assert len(curves) == 3 * 9 * 3 + 2 * 10
    for (world, setting, way), means in curves.items():
        if way is None:
            assert world in LINKED and len(means) == 6
            mean = expected(world, 1, setting), expected(world, 2, setting)
            gap = "gap error between the pools"
            assert statistics.mean(means) == pytest.approx((mean[0][gap] + mean[1][gap]) / 2)
            continue
        b = fitted(world, setting)[1]
        one, two = (lost(world, number, setting, str(way)) for number in TEST)
        assert means == pytest.approx([(x + y) / 2 / b for x, y in zip(one, two, strict=True)])
    for row in results.recovered:
        b = fitted(row.world, row.setting)[1]
        found = []
        for number in TEST:
            after = [gap / b for gap in lost(row.world, number, row.setting, str(row.way))[6:]]
            good = [k for k in range(12) if all(abs(gap) <= 0.1 for gap in after[k:])]
            found += [good[0] + 1] if good else []
        assert row.never == 1 - len(found) / 2
        assert row.median == (statistics.median(found) if found else None)
    assert len(results.recovered) == 3 * 9 * 3
    assert len({row.median for row in results.recovered}) > 3


def test_the_flags_and_the_extra_weight() -> None:
    results = small_win_weight()
    for world in (*LINKED, "loose pool", "fed wins"):
        way = "fed" if world == "fed wins" else None
        for first, last in ((1, 5), (6, 10), (11, 11)):
            for place in (Place.ACROSS, Place.INSIDE):
                own = [
                    bridge
                    for number in TEST
                    for night, where, bridge in tell(world, number, "present", way).flags
                    if first <= night <= last and where is place
                ]
                (row,) = (
                    r
                    for r in results.flagged
                    if (r.world, r.first, r.place) == (world, first, place)
                )
                assert (row.last, row.matches, row.flagged) == (last, len(own), sum(own))
        for row in (row for row in results.extra if row.world == world):
            told = [tell(world, number, row.setting, way) for number in TEST]
            for given, place in ((row.across, Place.ACROSS), (row.inside, Place.INSIDE)):
                total = sum(one.given[place] for one in told)
                assert given == pytest.approx(total / 2, abs=1e-9)
            assert row.weight == pytest.approx(row.across + row.inside)
            assert row.owed == sum(one.owed for one in told) / 2
    assert len(results.extra) == 4 * 10


def test_the_share_of_leagues_with_a_rating_at_the_end_of_the_range() -> None:
    rows = {(row.world, row.setting): row.share for row in small_win_weight().clamped}
    assert list(rows) == [(world, setting) for world in WORLDS for setting in names(world)]
    for (world, setting), share in rows.items():
        way = "fed" if world == "fed wins" else None
        assert share == sum(tell(world, number, setting, way).clamped for number in TEST) / 2


def test_the_group_is_connected_when_the_engine_says_so_of_every_player() -> None:
    row, other = small_win_weight().links
    assert other.world == "changing pools"
    before, counts = [], []
    for number in TEST:
        league = played("three a night", number)
        engine = RatingEngine(V1)
        met, count = 0, None
        for night in range(1, NIGHTS + 1):
            for at, game in enumerate(league.games):
                if game.night == night and game.place is not Place.EXHIBITION:
                    met += game.place is Place.ACROSS
                    engine.record(
                        Match(
                            match_id=str(at),
                            team_a=game.team_a,
                            team_b=game.team_b,
                            games=(game.score,),
                            played_on=day(night),
                            rating_format=RatingFormat.DOUBLES,
                            match_type=MatchType.LEAGUE,
                            game_format=GameFormat(),
                            sequence=at,
                        )
                    )
            says = [
                engine.player_summary(
                    p, RatingFormat.DOUBLES, as_of=day(night)
                ).connectivity.connected
                for p in league.pools[1]
            ]
            if night == FIRST - 1:
                before.append(statistics.mean(says))
            if night >= FIRST - 1 and all(says) and count is None:
                count = met
        counts.append(count)
    known = [count for count in counts if count is not None]
    assert row.world == "three a night" and isinstance(WORLDS[row.world], LinkWorld)
    assert row.before == statistics.mean(before)
    assert row.median == (statistics.median(known) if known else None)
    assert row.never == 1 - len(known) / 2
