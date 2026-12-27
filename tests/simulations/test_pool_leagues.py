# SPDX-License-Identifier: AGPL-3.0-or-later
"""Each world of the study of win_weight and bridges does what it says."""

import random
import statistics
from collections import Counter
from dataclasses import replace

import pytest
from open_engine import expected_point_share

from open_evaluation.simulations.league import SKILL_RANGE, TRUTH_SCALE, seeded
from open_evaluation.simulations.pool_leagues import (
    KINDS_OF_DRAWS,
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

SEED = 3
SHORT = Season(nights=9, event=4, thrown=2)
PLAIN = ThrowWorld("plain")
LINKED = LinkWorld("linked")
FED = LinkWorld("fed", meeting=Meeting.FED)
LOOSE = LinkWorld("loose", meeting=Meeting.NEVER, group=0)


def draws(part: str, number: int = 0) -> dict[str, random.Random]:
    rng = seeded(SEED, part, number)
    return {kind: random.Random(rng.getrandbits(64)) for kind in KINDS_OF_DRAWS}


def on(league: PoolLeague, night: int, place: Place | None = None) -> list[Game]:
    return [g for g in league.games if g.night == night and place in (None, g.place)]


def replayed(
    part: str,
    league: PoolLeague,
    *,
    form_sd: float = 0.6,
    across_sd: float = 0.6,
    coasting: bool = False,
    closing_sd: float = 0.0,
) -> list[tuple[int, int]]:
    """Every score again, from the draws and the rules of the plan alone."""
    own = draws(part)
    edge = {p: own["closing edges"].gauss(0, 1) * closing_sd for p in league.skill[0]}
    scores = []
    for game in league.games:
        apart = game.place is Place.EXHIBITION
        form = own["exhibition form" if apart else "form"]
        rallies = own["exhibition rallies" if apart else "rallies"]
        sd = {Place.EXHIBITION: 0.6, Place.ACROSS: across_sd, Place.INSIDE: form_sd}[game.place]
        skill = league.skill[game.night - 1]
        mean_a, mean_b = (sum(skill[p] for p in t) / 2 for t in (game.team_a, game.team_b))
        edge_a, edge_b = (sum(edge[p] for p in t) / 2 for t in (game.team_a, game.team_b))
        level = mean_a - mean_b + sd * form.gauss(0, 1)
        a = b = 0
        while max(a, b) < 11 or abs(a - b) < 2:
            now = level + (edge_a - edge_b if max(a, b) >= 9 else 0)
            chance = 1 / (1 + 10 ** (-now / 2.9))
            if coasting and abs(a - b) >= 4:
                chance = 0.5
            if rallies.random() < chance:
                a += 1
            else:
                b += 1
        scores.append((a, b))
    return scores


def scores(league: PoolLeague) -> list[tuple[int, int]]:
    return [game.score for game in league.games]


def test_the_kinds_of_draws_keep_their_order() -> None:
    # Another order changes every number of the study.
    assert KINDS_OF_DRAWS == (
        "skills of the pool",
        "skills of the others",
        "schedule",
        "form",
        "rallies",
        "skill steps",
        "closing edges",
        "presence",
        "exhibitions",
        "exhibition form",
        "exhibition rallies",
    )


def test_the_season_of_the_study() -> None:
    assert SEASON == Season(nights=40, event=21, thrown=5)
    assert (SEASON.last_thrown, SEASON.nights_after) == (25, 15)
    with pytest.raises(ValueError):
        Season(nights=9, event=1, thrown=2)
    with pytest.raises(ValueError):
        Season(nights=5, event=4, thrown=2)


# Part 1


def test_everybody_plays_every_round_and_the_thrower_is_the_first_player() -> None:
    league = PLAIN.play(SEED, 0, SHORT)
    assert len(league.skill) == 9 and len(league.pools) == 1 and len(league.pools[0]) == 32
    assert league.first == "P01"
    for night in range(1, 10):
        games = on(league, night)
        assert [game.sequence for game in games] == list(range(24))
        for start in (0, 8, 16):
            seats = [p for game in games[start : start + 8] for p in game.players]
            assert sorted(seats) == sorted(league.pools[0])
        assert {game.place for game in games} == {Place.INSIDE}
        assert league.skill[night - 1]["P01"] == 4.4


@pytest.mark.parametrize(
    ("change", "rules"),
    [
        ({}, {}),
        ({"form_sd": 0.3}, {"form_sd": 0.3}),
        ({"form_sd": 1.2}, {"form_sd": 1.2}),
        ({"coasting": True}, {"coasting": True}),
        ({"closing_sd": 0.5}, {"closing_sd": 0.5}),
        ({"step_sd": 0.05}, {}),
    ],
)
def test_a_score_of_part_1_follows_from_the_draws(change: dict, rules: dict) -> None:
    league = replace(PLAIN, **change).play(SEED, 0, SHORT)
    assert scores(league) == replayed("win weight", league, **rules)


def test_the_skills_of_part_1() -> None:
    low, high = SKILL_RANGE
    plain = PLAIN.play(SEED, 0, SHORT).skill
    own = draws("win weight")["skills of the pool"]
    drawn = [max(low, min(high, own.gauss(3.8, 0.5))) for _ in range(32)]
    # The thrower's own draw is taken and not used.
    assert list(plain[0].values()) == [4.4, *drawn[1:]]
    assert all(skill == plain[0] for skill in plain)
    assert replace(PLAIN, thrower=3.8).play(SEED, 0, SHORT).skill[0] == {**plain[0], "P01": 3.8}
    wide = replace(PLAIN, skill_sd=0.8).play(SEED, 0, SHORT).skill[0]
    own = draws("win weight")["skills of the pool"]
    assert (
        list(wide.values())[1:] == [max(low, min(high, own.gauss(3.8, 0.8))) for _ in range(32)][1:]
    )


@pytest.mark.parametrize("world", [replace(PLAIN, step_sd=0.05), replace(LINKED, step_sd=0.05)])
def test_skills_change_before_every_night_after_the_first(world: ThrowWorld | LinkWorld) -> None:
    league = world.play(SEED, 0, SEASON)
    steps = [
        later[p] - earlier[p]
        for earlier, later in zip(league.skill, league.skill[1:], strict=False)
        for p in earlier
        if SKILL_RANGE[0] < later[p] < SKILL_RANGE[1] and p != league.first
    ]
    assert statistics.stdev(steps) == pytest.approx(0.05, rel=0.08)
    assert all(
        low <= v <= high for low, high in [SKILL_RANGE] for s in league.skill for v in s.values()
    )
    moved = {s[league.first] for s in league.skill}
    assert (len(moved) == 1) == isinstance(world, ThrowWorld)
    still = replace(world, step_sd=0.0).play(SEED, 0, SEASON)
    assert still.skill[0] == league.skill[0]
    assert [g.players for g in still.games] == [g.players for g in league.games]


def test_a_changing_skill_stays_in_the_range_of_all_skills() -> None:
    low, high = SKILL_RANGE
    skills = [
        value
        for skill in replace(PLAIN, step_sd=1.0).play(SEED, 0, SHORT).skill
        for value in skill.values()
    ]
    assert (min(skills), max(skills)) == (low, high)


def test_worlds_of_a_part_share_their_draws() -> None:
    plain, noisy = PLAIN.play(SEED, 0, SHORT), replace(PLAIN, form_sd=1.2).play(SEED, 0, SHORT)
    assert [g.players for g in plain.games] == [g.players for g in noisy.games]
    assert scores(plain) != scores(noisy)
    assert PLAIN.play(SEED, 1, SHORT).skill != plain.skill


@pytest.mark.parametrize("way", list(Way))
def test_only_the_throwers_matches_on_the_thrown_nights_change(way: Way) -> None:
    twin = PLAIN.play(SEED, 0, SEASON)
    thrown = PLAIN.thrown(twin, way, SEASON)
    assert thrown.skill == twin.skill and thrown.pools == twin.pools
    changed = 0
    for before, after in zip(twin.games, thrown.games, strict=True):
        assert replace(after, score=before.score) == before
        if not (21 <= before.night <= 25 and "P01" in before.players):
            assert after == before
            continue
        changed += 1
        own = 0 if "P01" in before.team_a else 1
        mine, theirs = after.score[own], after.score[1 - own]
        won = before.score[own] > before.score[1 - own]
        if way is Way.LOSE_BADLY:
            assert (mine, theirs) == (0, 11)
        elif way is Way.LOSE_NARROWLY:
            assert (mine, theirs) == (9, 11)
        elif won:
            assert (mine, theirs) == (11, 9)
        else:
            assert after == before
    assert changed == 15
    assert [str(way) for way in Way] == ["lose 0-11", "lose 9-11", "win only 11-9"]


# Part 2


@pytest.mark.parametrize("cross", [1, 3, 6])
def test_the_pools_meet_from_the_event_on(cross: int) -> None:
    league = replace(LINKED, cross=cross).play(SEED, 0, SHORT)
    main, group = map(set, league.pools)
    assert (len(main), len(group)) == (32, 12)
    for night in range(1, 10):
        games = [game for game in on(league, night) if game.sequence is not None]
        assert [game.sequence for game in games] == list(range(len(games)))
        met = [at for at, game in enumerate(games) if game.place is Place.ACROSS]
        if night < 4:
            assert not met and len(games) == 3 * 11
            continue
        assert len(met) == cross
        at = 0
        for number in range(3):
            here = len(range(number, cross, 3))
            size = here + (32 - 2 * here) // 4 + (12 - 2 * here) // 4
            own = games[at : at + size]
            assert [game.place for game in own] == [Place.ACROSS] * here + [Place.INSIDE] * (
                size - here
            )
            seats = [p for game in own for p in game.players]
            assert len(set(seats)) == len(seats)
            at += size
        assert at == len(games)
        for game in games:
            a, b = set(game.team_a), set(game.team_b)
            if game.place is Place.ACROSS:
                assert a <= main and b <= group
            else:
                assert a | b <= main or a | b <= group


@pytest.mark.parametrize(
    ("change", "rules"),
    [({}, {}), ({"across_sd": 1.2}, {"across_sd": 1.2}), ({"step_sd": 0.05}, {})],
)
def test_a_score_of_part_2_follows_from_the_draws(change: dict, rules: dict) -> None:
    league = replace(LINKED, **change).play(SEED, 0, SHORT)
    assert scores(league) == replayed("bridges", league, **rules)


def test_exhibitions_come_first_on_every_night_with_links_and_are_never_entered() -> None:
    league = LINKED.play(SEED, 0, SHORT)
    main, group = map(set, league.pools)
    for night in range(1, 10):
        games = on(league, night)
        shown = [game for game in games if game.place is Place.EXHIBITION]
        assert len(shown) == (12 if night >= 4 else 0)
        assert games[: len(shown)] == shown
        assert all(game.sequence is None for game in shown)
        for game in shown:
            assert set(game.team_a) <= main and set(game.team_b) <= group
    assert len({p for g in league.games if g.sequence is None for p in g.players}) > 30


def test_the_skills_of_the_two_pools() -> None:
    low, high = SKILL_RANGE
    league = replace(LINKED, group=20).play(SEED, 0, SHORT)
    own = draws("bridges")
    main = [max(low, min(high, own["skills of the pool"].gauss(3.8, 0.4))) for _ in range(32)]
    group = [max(low, min(high, own["skills of the others"].gauss(3.2, 0.4))) for _ in range(20)]
    assert list(league.skill[0].values()) == main + group
    assert [len(pool) for pool in league.pools] == [32, 20]
    level = replace(LINKED, group_mean=3.8).play(SEED, 0, SHORT)
    own = draws("bridges")["skills of the others"]
    assert [level.skill[0][p] for p in level.pools[1]] == [
        max(low, min(high, own.gauss(3.8, 0.4))) for _ in range(12)
    ]


def test_the_same_travellers_are_the_first_four_of_each_pool() -> None:
    league = replace(LINKED, travellers=True).play(SEED, 0, SEASON)
    met = Counter(p for g in league.games if g.place is Place.ACROSS for p in g.players)
    assert set(met) == {*league.pools[0][:4], *league.pools[1][:4]}
    assert sum(met.values()) == 4 * 3 * 20


def test_twelve_of_a_loose_pool_come_each_night() -> None:
    league = LOOSE.play(SEED, 0, SEASON)
    assert [len(pool) for pool in league.pools] == [44]
    own = draws("bridges")
    assert list(league.skill[0].values()) == [
        max(2.5, min(5.5, own["skills of the pool"].gauss(3.8, 0.4))) for _ in range(44)
    ]
    evenings = set()
    # Who comes has draws of its own, so that it changes nothing else.
    presence = own["presence"]
    for night in range(1, 41):
        drawn = set(presence.sample(league.pools[0], 12))
        games = on(league, night)
        assert len(games) == 9 and {game.place for game in games} == {Place.INSIDE}
        for start in (0, 3, 6):
            here = frozenset(p for game in games[start : start + 3] for p in game.players)
            assert here == drawn
            evenings.add((night, here))
    assert len(evenings) == 40
    assert len({p for _, here in evenings for p in here}) == 44


def test_the_group_feeds_the_first_player_on_the_event_nights_only() -> None:
    twin = FED.play(SEED, 0, SEASON)
    league = FED.thrown(twin, SEASON)
    first, group = twin.pools[0][0], set(twin.pools[1])
    partners = Counter()
    for night in range(1, 41):
        fed = on(league, night, Place.ACROSS)
        assert len(fed) == (3 if 21 <= night <= 25 else 0)
        for game in fed:
            assert game.team_a[0] == first and set(game.team_b) <= group
            assert game.score == (11, 0)
            partners[game.team_a[1]] += 1
        assert sum(first in game.players for game in on(league, night)) == 3
    assert len(partners) > 5 and group.isdisjoint(partners)
    differ = [(a, b) for a, b in zip(twin.games, league.games, strict=True) if a.score != b.score]
    assert differ and all(a.place is Place.ACROSS for a, _ in differ)
    assert all(replace(b, score=a.score) == a for a, b in differ)
    assert scores(twin) == replayed("bridges", twin)
    assert all(game.sequence is not None for game in league.games)


def test_everybody_else_in_the_main_pool_can_partner_the_fed_player() -> None:
    season = Season(nights=12, event=2, thrown=10)
    partners = set()
    for number in range(8):
        league = FED.play(SEED, number, season)
        partners |= {g.team_a[1] for g in league.games if g.place is Place.ACROSS}
    assert partners == set(league.pools[0][1:])


def test_the_chance_of_a_point_is_that_of_the_engine() -> None:
    assert expected_point_share(4.0, 3.5, TRUTH_SCALE) == pytest.approx(
        1 / (1 + 10 ** (-0.5 / 2.9))
    )
