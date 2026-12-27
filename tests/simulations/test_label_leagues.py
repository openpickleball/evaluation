# SPDX-License-Identifier: AGPL-3.0-or-later
"""Each world of the reliability study does what it says."""

import random
import statistics
from collections import Counter

import pytest
from open_engine import Match, MatchType, expected_point_share

from open_evaluation.simulations.label_leagues import (
    KINDS_OF_DRAWS,
    Event,
    LabelLeague,
    LabelWorld,
    play_labelled,
)
from open_evaluation.simulations.league import (
    SKILL_RANGE,
    TRUTH_SCALE,
    draw_skills,
    night_date,
    seeded,
)

SEED = 3
NIGHTS = 26
STEADY = LabelWorld("steady")
POOL = [f"P{number:02d}" for number in range(1, 29)]
OTHERS = [f"Q{number:02d}" for number in range(1, 9)]


def league(world: LabelWorld, number: int = 0, *, honest: bool = False) -> LabelLeague:
    return play_labelled(world, SEED, number, NIGHTS, honest=honest)


def of(event: Event) -> LabelLeague:
    return league(LabelWorld(event, event))


def matches(found: LabelLeague) -> list[Match]:
    return [match for night in found.nights for match in night]


def players(match: Match) -> set[str]:
    return {*match.team_a, *match.team_b}


def noise(world: LabelWorld, kind: MatchType, leagues: int = 3, *, honest: bool = False) -> float:
    """The mean squared difference between the played point share and the true one."""
    squares = []
    for number in range(leagues):
        found = league(world, number, honest=honest)
        for night, skill in zip(found.nights, found.skill, strict=True):
            for match in night:
                if match.match_type is kind:
                    ((a, b),) = match.games
                    level_a, level_b = (
                        statistics.fmean(skill[p] for p in team)
                        for team in (match.team_a, match.team_b)
                    )
                    true = expected_point_share(level_a, level_b, TRUTH_SCALE)
                    squares.append((a / (a + b) - true) ** 2)
    return statistics.fmean(squares)


def test_the_kinds_of_draws_keep_their_order() -> None:
    # Another order changes every number of the study.
    assert KINDS_OF_DRAWS == (
        "skills of the pool",
        "skills of the others",
        "attendance rates",
        "attendance",
        "schedule",
        "match types",
        "skill steps",
        "form",
        "rallies",
    )


def test_a_steady_league_is_random_doubles_among_those_who_came() -> None:
    found = league(STEADY)
    assert len(found.nights) == len(found.skill) == NIGHTS
    assert list(found.regulars) == POOL
    assert found.special == ()
    assert all(skill == found.skill[0] for skill in found.skill)
    seats = Counter()
    for at, night in enumerate(found.nights):
        assert len(night) % 3 == 0 and night
        assert [match.sequence for match in night] == list(range(len(night)))
        assert {match.played_on for match in night} == {night_date(at)}
        per_round = len(night) // 3
        for first in range(0, len(night), per_round):
            seated = [p for match in night[first : first + per_round] for p in players(match)]
            assert len(set(seated)) == len(seated) == 4 * per_round
        seats.update({player for match in night for player in players(match)})
    # Attendance lies between 0.4 and 1, and is not the same for everybody.
    assert max(seats.values()) >= 22
    assert min(seats.values()) <= 15
    kinds = Counter(match.match_type for match in matches(found))
    assert 0.65 < kinds[MatchType.SELF_REPORTED] / len(matches(found)) < 0.85
    for match in matches(found):
        confirmed = match.match_type is MatchType.SELF_REPORTED
        assert match.confirmed_by == (players(match) if confirmed else set())


def test_true_skill_has_the_mean_and_spread_of_the_world() -> None:
    def spread(world: LabelWorld) -> tuple[float, float]:
        skills = [x for number in range(40) for x in play_skills(world, number)]
        return statistics.fmean(skills), statistics.stdev(skills)

    def play_skills(world: LabelWorld, number: int) -> list[float]:
        return list(play_labelled(world, SEED, number, 1).skill[0].values())

    mean, sd = spread(STEADY)
    assert mean == pytest.approx(3.8, abs=0.05) and sd == pytest.approx(0.5, abs=0.03)
    mean, sd = spread(LabelWorld("wider", skill_sd=0.8))
    assert mean == pytest.approx(3.8, abs=0.08) and 0.65 < sd < 0.8


def test_every_world_has_the_same_pool_attendance_and_first_night() -> None:
    steady = league(STEADY)
    for event in Event:
        found = of(event)
        assert {p: found.skill[0][p] for p in POOL} == steady.skill[0]
    # The matches of the first night are the same too, where nothing has happened yet.
    for event in (Event.SHOCK, Event.IMPROVERS, Event.NEWCOMERS, Event.TANKING, Event.BREAKS):
        assert of(event).nights[0] == steady.nights[0]


def test_drift_moves_everybody_before_each_night_after_the_first() -> None:
    found = league(LabelWorld("drift", step_sd=0.05))
    steps = [
        after[player] - before[player]
        for before, after in zip(found.skill, found.skill[1:], strict=False)
        for player in POOL
    ]
    assert found.skill[0] == league(STEADY).skill[0]
    # A skill at the end of the range can stay where it is.
    assert len(steps) == 25 * 28 and steps.count(0) < 20
    assert statistics.stdev(steps) == pytest.approx(0.05, abs=0.005)
    assert statistics.fmean(steps) == pytest.approx(0, abs=0.006)
    low, high = SKILL_RANGE
    assert all(low <= x <= high for skill in found.skill for x in skill.values())


def test_a_shock_is_one_drop_before_night_14() -> None:
    found = of(Event.SHOCK)
    assert list(found.special) == POOL[:4] and list(found.regulars) == POOL[4:]
    assert found.starts == 14
    first = found.skill[0]
    for night, skill in enumerate(found.skill, 1):
        for player in POOL:
            dropped = player in found.special and night >= 14
            expected = max(2.5, first[player] - 0.6) if dropped else first[player]
            assert skill[player] == pytest.approx(expected)


def test_improvers_rise_before_each_night_from_night_9_on() -> None:
    found = of(Event.IMPROVERS)
    assert list(found.special) == POOL[:4] and found.starts == 9
    first = found.skill[0]
    for night, skill in enumerate(found.skill, 1):
        for player in POOL:
            steps = max(0, night - 8) if player in found.special else 0
            assert skill[player] == pytest.approx(min(5.5, first[player] + 0.04 * steps))


def test_newcomers_join_on_night_10() -> None:
    found = of(Event.NEWCOMERS)
    assert list(found.special) == OTHERS[:4] and list(found.regulars) == POOL
    assert [found.skill[0][p] for p in found.special] == [2.5, 3.0, 4.6, 5.1]
    assert found.starts == 10
    for night, played in enumerate(found.nights, 1):
        came = {p for match in played for p in players(match)} & set(found.special)
        assert night >= 10 or not came
    assert {p for match in found.nights[9] for p in players(match)} & set(found.special)


@pytest.mark.parametrize(("mean", "low", "high"), [(3.0, 2.8, 3.2), (3.8, 3.6, 4.0)])
def test_a_closed_group_only_plays_itself(mean: float, low: float, high: float) -> None:
    world = LabelWorld("closed", Event.CLOSED_GROUP, group_mean=mean)
    found = league(world)
    group = set(found.special)
    assert list(found.special) == OTHERS and list(found.regulars) == POOL and found.starts == 1
    inside = [match for match in matches(found) if players(match) & group]
    assert inside and all(players(match) <= group for match in inside)
    share = statistics.fmean(m.match_type is MatchType.SELF_REPORTED for m in inside)
    assert 0.6 < share < 0.9
    skills = [play_labelled(world, SEED, n, 1).skill[0][p] for n in range(30) for p in group]
    assert low < statistics.fmean(skills) < high


def test_fixed_pairs_always_play_together_against_anybody() -> None:
    found = of(Event.FIXED_PAIRS)
    pairs = {tuple(OTHERS[at : at + 2]) for at in range(0, 8, 2)}
    assert list(found.special) == OTHERS and found.starts == 1
    against_pool = between = pool_only = 0
    for match in matches(found):
        paired = [team in pairs for team in (match.team_a, match.team_b)]
        for team, is_pair in zip((match.team_a, match.team_b), paired, strict=True):
            assert is_pair or not set(team) & set(OTHERS)
        between += all(paired)
        against_pool += sum(paired) == 1
        pool_only += not any(paired)
    assert between and against_pool and pool_only
    for night in found.nights:
        rounds = Counter(p for match in night for p in players(match))
        assert max(rounds.values()) <= 3


def test_tanking_loses_every_match_on_nights_14_to_18_and_then_stops() -> None:
    found, honest = of(Event.TANKING), league(LabelWorld("t", Event.TANKING), honest=True)
    tankers = set(found.special)
    assert list(found.special) == POOL[:2] and found.starts == 14
    assert found.skill == honest.skill
    thrown = opposed = 0
    for night, (own, twin) in enumerate(zip(found.nights, honest.nights, strict=True), 1):
        for match, other in zip(own, twin, strict=True):
            in_a, in_b = (bool(tankers & set(team)) for team in (match.team_a, match.team_b))
            if 14 <= night <= 18 and in_a != in_b:
                assert match.games == (((0, 11) if in_a else (11, 0)),)
                thrown += 1
            else:
                # The honest twin has the same draws, so all else is the same match.
                assert match == other
                opposed += in_a and in_b and 14 <= night <= 18
    assert thrown > 10


def test_tankers_who_meet_as_opponents_play_normally() -> None:
    world = LabelWorld("t", Event.TANKING)
    met = 0
    for number in range(30):
        found, honest = league(world, number), league(world, number, honest=True)
        for night in range(13, 18):
            pairs = zip(found.nights[night], honest.nights[night], strict=True)
            for match, other in pairs:
                if all(set(found.special) & set(t) for t in (match.team_a, match.team_b)):
                    met += 1
                    assert match == other
    assert met


def test_fabricators_add_three_matches_a_night_and_the_twin_has_none() -> None:
    world = LabelWorld("f", Event.FABRICATED)
    found, honest = league(world), league(world, honest=True)
    assert list(found.special) == POOL[:4] and found.starts == 1
    assert honest.nights == league(STEADY).nights
    winner, *partners = found.special
    for own, twin in zip(found.nights, honest.nights, strict=True):
        assert own[: len(twin)] == twin
        made_up = own[len(twin) :]
        assert [match.team_a for match in made_up] == [(winner, partner) for partner in partners]
        for match in made_up:
            assert match.games == ((11, 0),)
            assert match.match_type is MatchType.SELF_REPORTED
            assert players(match) == match.confirmed_by == set(found.special)
        assert len({match.match_id for match in own}) == len(own)


def test_breaks_are_nights_11_to_20_with_a_step_before_each() -> None:
    found = of(Event.BREAKS)
    away = set(found.special)
    assert list(found.special) == POOL[:4] and found.starts == 11
    for night, played in enumerate(found.nights, 1):
        came = {p for match in played for p in players(match)} & away
        assert not (came and 11 <= night <= 20)
    assert {p for match in found.nights[20] for p in players(match)} & away
    for at in range(1, NIGHTS):
        before, after = found.skill[at - 1], found.skill[at]
        moved = {player for player in POOL if before[player] != after[player]}
        assert moved == (away if 11 <= at + 1 <= 20 else set())
    steps = [
        later[p] - before[p]
        for number in range(8)
        for skill in [league(LabelWorld("b", Event.BREAKS), number).skill]
        for before, later in zip(skill[9:19], skill[10:20], strict=True)
        for p in away
    ]
    assert statistics.stdev(steps) == pytest.approx(0.05, abs=0.007)


def test_every_match_of_a_self_reporter_is_self_reported_and_no_other_one() -> None:
    found = of(Event.SELF_REPORTERS)
    assert list(found.special) == POOL[:8] and found.starts == 1
    for match in matches(found):
        own = bool(players(match) & set(found.special))
        assert (match.match_type is MatchType.SELF_REPORTED) == own


def test_each_world_has_its_noise_on_its_own_matches() -> None:
    # A form SD of 0.6 adds about 0.014 to the variance of a point share, and one of 1.2 four
    # times that. The points themselves add about 0.016.
    league_match, self_reported = MatchType.LEAGUE, MatchType.SELF_REPORTED
    for kind in (league_match, self_reported):
        assert 0.026 < noise(STEADY, kind) < 0.034
        assert 0.017 < noise(LabelWorld("less", form_sd=0.3), kind) < 0.024
        assert 0.045 < noise(LabelWorld("more", form_sd=1.2), kind) < 0.07
    own = LabelWorld("own", Event.SELF_REPORTERS, self_reported_form_sd=1.2)
    assert 0.026 < noise(own, league_match) < 0.034
    assert 0.045 < noise(own, self_reported) < 0.07


@pytest.mark.parametrize("event", list(Event))
@pytest.mark.parametrize("step_sd", [0.0, 0.05])
def test_the_form_is_on_every_match_of_every_event(event: Event, step_sd: float) -> None:
    # Without a form it would be about 0.016. The honest leagues have no thrown or made-up match.
    world = LabelWorld(event, event, step_sd=step_sd)
    for kind in (MatchType.LEAGUE, MatchType.SELF_REPORTED):
        assert 0.025 < noise(world, kind, 6, honest=True) < 0.036


def test_the_leagues_have_their_own_stream() -> None:
    first = seeded(SEED, "reliability", 0).getrandbits(64)
    expected = draw_skills(random.Random(first), POOL)
    assert league(STEADY).skill[0] == expected


def test_other_leagues_and_seeds_differ() -> None:
    assert play_labelled(STEADY, 3, 0, 2) == play_labelled(STEADY, 3, 0, 2)
    assert play_labelled(STEADY, 3, 0, 2) != play_labelled(STEADY, 3, 1, 2)
    assert play_labelled(STEADY, 3, 0, 2) != play_labelled(STEADY, 4, 0, 2)


def test_the_first_player_of_a_fixed_pair_decides_whether_it_comes() -> None:
    # The draws of attendance once more, in their order: a rate each, then a season each.
    rng = seeded(SEED, "reliability", 0)
    draws = {kind: random.Random(rng.getrandbits(64)) for kind in KINDS_OF_DRAWS}
    rates = [draws["attendance rates"].uniform(0.4, 1) for _ in (*POOL, *OTHERS)]
    comes = {
        player: [draws["attendance"].random() < rate for _ in range(NIGHTS)]
        for player, rate in zip((*POOL, *OTHERS), rates, strict=True)
    }
    came = [set().union(*map(players, night)) for night in of(Event.FIXED_PAIRS).nights]
    for first, second in zip(OTHERS[::2], OTHERS[1::2], strict=True):
        # A team can sit out a round, but in this league no pair sits out all three.
        assert [first in night for night in came] == comes[first]
        assert [second in night for night in came] == comes[first]
        assert comes[second] != comes[first]
