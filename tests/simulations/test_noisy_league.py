# SPDX-License-Identifier: AGPL-3.0-or-later
import os
import statistics
import subprocess
import sys
from collections import Counter
from itertools import combinations

import pytest
from open_engine import MatchType

from open_evaluation.simulations.league import SKILL_RANGE
from open_evaluation.simulations.noisy_league import (
    EVERYONE,
    INSIDE,
    OUTSIDERS,
    Assumption,
    Edges,
    Population,
    fixed_pairs,
    foursome,
    play_noisy,
    random_doubles,
)
from open_evaluation.simulations.study import PLAYED, Moment, SimulatedLeague

SEED = 3
POOL = Population("pool", 32)
FOURSOME = Population("foursome", 24, 4, foursome, exhibitions=12)
PAIRS = Population("pairs", 24, 8, fixed_pairs, paired=True, exhibitions=12)
EIGHT = Population("eight", 24, 8, random_doubles, exhibitions=12)
ALONE = Population("alone", 24, 4, foursome, joins=False, exhibitions=12)
STEADY = Assumption("steady")


def league(
    population: Population = POOL,
    assumption: Assumption = STEADY,
    nights: int = 26,
    number: int = 0,
) -> SimulatedLeague:
    return play_noisy(
        SEED, number, nights, scenario="test", population=population, assumption=assumption
    )


def played(found: SimulatedLeague) -> list[Moment]:
    return [moment for moment in found.moments if moment.place == PLAYED]


def inside(found: SimulatedLeague, night: int) -> list[Moment]:
    """The played matches of the group among itself."""
    group = set(found.group)
    return [m for m in played(found) if m.night == night and group >= {*m.team_a, *m.team_b}]


def self_reported(moments: list[Moment]) -> list[Moment]:
    return [m for m in moments if m.entered and m.entered.match_type is MatchType.SELF_REPORTED]


def test_everybody_plays_every_round() -> None:
    found = league(nights=3)
    seats = Counter((m.night, p) for m in played(found) for p in (*m.team_a, *m.team_b))
    assert len(seats) == 3 * 32
    assert set(seats.values()) == {3}


@pytest.mark.parametrize("population", [FOURSOME, ALONE])
def test_each_of_the_foursome_partners_each_other_one_once_a_night(population: Population) -> None:
    found = league(population, nights=3)
    pairs = sorted(combinations(sorted(found.group), 2))
    for night in range(3):
        teams = [tuple(sorted(t)) for m in inside(found, night) for t in (m.team_a, m.team_b)]
        assert sorted(teams) == pairs


def test_each_fixed_pair_meets_each_other_pair_once_a_night() -> None:
    found = league(PAIRS, nights=2)
    for night in range(2):
        meetings = [frozenset((m.team_a, m.team_b)) for m in inside(found, night)]
        pairs = {team for meeting in meetings for team in meeting}
        assert len(pairs) == 4
        assert len(meetings) == len(set(meetings)) == 6


@pytest.mark.parametrize("population", [FOURSOME, PAIRS, EIGHT])
def test_the_group_joins_the_outsiders_on_every_fourth_night_only(population: Population) -> None:
    found = league(population, nights=8)
    group = set(found.group)
    mixed = {m.night for m in played(found) if 0 < len(group & {*m.team_a, *m.team_b}) < 4}
    assert mixed == {3, 7}


def test_a_group_without_outside_play_never_meets_an_outsider() -> None:
    found = league(ALONE, nights=8)
    group = set(found.group)
    assert all(len(group & {*m.team_a, *m.team_b}) in (0, 4) for m in played(found))


def test_a_group_reports_its_own_matches_itself_and_three_in_four_of_the_others() -> None:
    found = league(FOURSOME)
    group = set(found.group)
    own = [m for m in played(found) if group >= {*m.team_a, *m.team_b}]
    others = [m for m in played(found) if not group >= {*m.team_a, *m.team_b}]
    assert len(self_reported(own)) == len(own) > 0
    assert len(self_reported(others)) / len(others) == pytest.approx(0.75, abs=0.05)


def test_all_four_players_confirm_a_self_reported_match() -> None:
    for assumption in (STEADY, Assumption("fabricated", fabricators=4)):
        for moment in self_reported(list(league(assumption=assumption, nights=2).moments)):
            assert moment.entered is not None
            assert moment.entered.confirmed_by == {*moment.team_a, *moment.team_b}


def noise(found: SimulatedLeague, match_type: MatchType) -> float:
    entered = [
        (m.true_share, m.entered.games[0])
        for m in found.moments
        if m.entered and m.entered.match_type is match_type
    ]
    return statistics.fmean((share - a / (a + b)) ** 2 for share, (a, b) in entered)


def test_only_a_larger_form_sd_makes_self_reports_noisier_than_the_league() -> None:
    def ratio(sd: float) -> float:
        found = [league(assumption=Assumption("x", self_reported_sd=sd), number=n) for n in (0, 1)]
        return statistics.fmean(
            noise(x, MatchType.SELF_REPORTED) / noise(x, MatchType.LEAGUE) for x in found
        )

    assert ratio(0.6) == pytest.approx(1, abs=0.2)
    assert 1.2 < ratio(0.9) < ratio(1.2) < ratio(1.8)


def test_skill_changes_only_when_asked_and_stays_in_its_range() -> None:
    steady = league(nights=26).skill
    assert league(nights=1).skill == steady
    changed = league(assumption=Assumption("changing", step_sd=0.05)).skill
    moved = [changed[player] - steady[player] for player in steady]
    # 25 steps of 0.05 have an SD of 0.25.
    assert 0.15 < statistics.pstdev(moved) < 0.35
    wild = league(assumption=Assumption("wild", step_sd=5.0)).skill.values()
    assert min(wild) == SKILL_RANGE[0]
    assert max(wild) == SKILL_RANGE[1]


def test_the_first_night_is_played_before_any_change() -> None:
    changing = league(assumption=Assumption("changing", step_sd=0.05), nights=1)
    assert changing == league(nights=1)


def test_one_self_reported_score_in_ten_is_entered_for_the_wrong_teams() -> None:
    found = [league(assumption=Assumption("wrong", wrong_share=0.1), number=n) for n in range(3)]
    swapped = Counter(
        (m.entered.match_type, (m.entered.games[0][0] > m.entered.games[0][1]) != m.a_won)
        for x in found
        for m in x.moments
        if m.entered
    )
    assert swapped[MatchType.LEAGUE, True] == 0
    wrong, right = (swapped[MatchType.SELF_REPORTED, wrong] for wrong in (True, False))
    assert wrong / (wrong + right) == pytest.approx(0.1, abs=0.025)


def test_eight_players_leave_out_the_matches_that_they_lost() -> None:
    found = league(assumption=Assumption("one-sided", winners_only=8), nights=60)
    absent = [m for m in played(found) if m.entered is None]
    losers = [set(m.team_b if m.a_won else m.team_a) for m in absent]
    often = {p for p, _ in Counter(p for team in losers for p in team).most_common(8)}
    assert all(team & often for team in losers)
    # A match is self-reported (3 in 4) by one of the 8 of 32 whose team lost (1 in 2).
    assert len(absent) / len(played(found)) == pytest.approx(0.75 / 4 / 2, abs=0.03)


def test_four_players_enter_three_matches_a_week_that_were_never_played() -> None:
    found = league(assumption=Assumption("fabricated", fabricators=4), nights=3)
    winners = set()
    for night in range(3):
        last = [m for m in found.moments if m.night == night][-3:]
        assert all(m.place is None and m.a_won is None for m in last)
        entered = [m.entered for m in last if m.entered]
        assert [match.games for match in entered] == [((11, 0),)] * 3
        assert {match.match_type for match in entered} == {MatchType.SELF_REPORTED}
        assert len({match.team_a for match in entered}) == 3
        assert [match.sequence for match in entered] == [24, 25, 26]
        winners |= set.intersection(*(set(match.team_a) for match in entered))
        assert len({p for m in last for p in (*m.team_a, *m.team_b)}) == 4
    assert len(winners) == 1
    assert sum(m.place is None for m in found.moments) == 9


def test_an_edge_is_the_same_whenever_two_teams_meet() -> None:
    edges = Edges(7, 0.3)
    edge = edges.between(("a", "b"), ("c", "d"))
    assert edge != 0
    assert edges.between(("b", "a"), ("d", "c")) == edge
    assert edges.between(("c", "d"), ("a", "b")) == -edge
    assert edges.between(("a", "c"), ("b", "d")) not in (edge, -edge)
    assert Edges(7, 0.0).between(("a", "b"), ("c", "d")) == 0


def test_edges_have_the_standard_deviation_asked_for() -> None:
    edges = Edges(7, 0.3)
    drawn = [edges.between((f"a{n}", "b"), ("c", "d")) for n in range(400)]
    assert statistics.pstdev(drawn) == pytest.approx(0.3, abs=0.04)


def test_an_edge_decides_matches_and_not_what_true_skill_gives() -> None:
    steady, edged = (league(PAIRS, Assumption("x", edge_sd=sd), nights=26) for sd in (0.0, 50.0))
    assert [m.true_share for m in steady.moments] == [m.true_share for m in edged.moments]
    results: dict[frozenset[tuple[str, str]], set[tuple[str, str]]] = {}
    for m in edged.moments:
        winner = m.team_a if m.a_won else m.team_b
        results.setdefault(frozenset((m.team_a, m.team_b)), set()).add(winner)
    # An edge of this size always wins, in the league and in the exhibitions.
    assert {len(winners) for winners in results.values()} == {1}


@pytest.mark.parametrize("population", [FOURSOME, ALONE, PAIRS, EIGHT])
def test_exhibitions_come_before_the_matches_of_a_night_and_are_never_entered(
    population: Population,
) -> None:
    found = league(population, nights=4)
    group = set(found.group)
    for night in range(4):
        moments = [m for m in found.moments if m.night == night]
        assert [m.place for m in moments[:24]] == [INSIDE] * 12 + [OUTSIDERS] * 12
        assert all(m.place == PLAYED for m in moments[24:])
        assert all(m.entered is None for m in moments[:24])
        for m in moments[:12]:
            assert group >= {*m.team_a, *m.team_b}
        for m in moments[12:24]:
            assert group >= set(m.team_a)
            assert not group & set(m.team_b)


def test_the_exhibition_teams_of_fixed_pairs_are_the_pairs() -> None:
    found = league(PAIRS, nights=3)
    pairs = {team for m in inside(found, 0) for team in (m.team_a, m.team_b)}
    for m in found.moments:
        if m.place == INSIDE:
            assert {m.team_a, m.team_b} <= pairs
        if m.place == OUTSIDERS:
            assert m.team_a in pairs


def test_a_pool_without_a_group_has_exhibitions_among_all_its_players() -> None:
    found = league(Population("mixed", 32, exhibitions=12), nights=10)
    shown = [m for m in found.moments if m.place != PLAYED]
    assert Counter(m.night for m in shown) == dict.fromkeys(range(10), 12)
    assert {m.place for m in shown} == {EVERYONE}
    assert len({p for m in shown for p in (*m.team_a, *m.team_b)}) == 32


def test_exhibitions_change_no_match_that_is_entered() -> None:
    without = Population("pairs", 24, 8, fixed_pairs, paired=True)
    for assumption in (STEADY, Assumption("edge", edge_sd=0.3)):
        entered = [m for m in league(PAIRS, assumption).moments if m.place == PLAYED]
        assert entered == list(league(without, assumption).moments)


@pytest.mark.parametrize("population", [FOURSOME, Population("mixed", 32, exhibitions=12)])
def test_exhibitions_keep_the_form_of_a_league_match_when_self_reports_are_noisier(
    population: Population,
) -> None:
    steady, noisier = (
        league(population, Assumption("x", self_reported_sd=sd)).moments for sd in (0.6, 1.2)
    )
    shown, noisier_shown = (
        [
            (m.night, m.place, m.team_a, m.team_b, m.true_share, m.a_won)
            for m in moments
            if m.place != PLAYED
        ]
        for moments in (steady, noisier)
    )
    assert len(shown) >= 26 * 12
    assert shown == noisier_shown
    played_games, noisier_games = (
        [m.entered.games for m in self_reported(list(moments)) if m.entered]
        for moments in (steady, noisier)
    )
    assert played_games != noisier_games


def test_a_match_is_settled_once_each_player_has_five_entered_matches() -> None:
    for assumption in (STEADY, Assumption("one-sided", winners_only=8, fabricators=4)):
        for population in (POOL, FOURSOME):
            count: Counter[str] = Counter()
            found = league(population, assumption, nights=5)
            for m in found.moments:
                names = (*m.team_a, *m.team_b)
                assert m.settled == all(count[p] >= 5 for p in names)
                if m.entered:
                    count.update(names)
            assert {m.settled for m in found.moments} == {True, False}


@pytest.mark.parametrize(
    "assumption",
    [
        Assumption("noise", self_reported_sd=1.8),
        Assumption("changing", step_sd=0.05),
        Assumption("wrong", wrong_share=0.1),
        Assumption("one-sided", winners_only=8),
        Assumption("fabricated", fabricators=4),
        Assumption("edge", edge_sd=0.3),
    ],
)
def test_worlds_share_the_schedule_and_the_match_types(assumption: Assumption) -> None:
    def plan(found: SimulatedLeague) -> list[object]:
        return [(m.team_a, m.team_b, m.entered and m.entered.match_type) for m in played(found)]

    pairs = list(zip(plan(league()), plan(league(assumption=assumption)), strict=True))
    assert all(a[:2] == b[:2] and b[2] in (a[2], None) for a, b in pairs)


def test_populations_share_the_true_skills() -> None:
    skills = [league(population, nights=1).skill for population in (POOL, FOURSOME, PAIRS)]
    for skill in skills[1:]:
        assert skill == {player: skills[0][player] for player in skill}


def test_matches_have_their_own_ids_in_order_of_play() -> None:
    found = league(PAIRS, Assumption("fabricated", fabricators=4), nights=4)
    entered = [m.entered for m in found.moments if m.entered]
    order = [(match.played_on, match.sequence) for match in entered]
    assert order == sorted(set(order))
    assert len({match.match_id for match in entered}) == len(entered)


def test_another_league_number_and_another_seed_give_other_leagues() -> None:
    found = [league(nights=1), league(nights=1, number=1)]
    found.append(play_noisy(4, 0, 1, scenario="test", population=POOL, assumption=STEADY))
    found.append(play_noisy(SEED, 0, 1, scenario="other", population=POOL, assumption=STEADY))
    assert len({tuple(x.skill.values()) for x in found}) == 4


def test_a_league_does_not_depend_on_the_hash_seed() -> None:
    script = (
        "from test_noisy_league import *\n"
        "every = Assumption('all', 1.0, 0.05, 0.1, 8, 4, 0.3)\n"
        "print([(m.team_a, m.team_b, m.true_share, m.a_won, m.entered and m.entered.games)"
        " for m in league(PAIRS, every, nights=4).moments])"
    )
    printed = {
        subprocess.run(
            [sys.executable, "-c", script],
            env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": os.path.dirname(__file__)},
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for seed in ("1", "2")
    }
    assert len(printed) == 1
    assert len(printed.pop()) > 1000
