# SPDX-License-Identifier: AGPL-3.0-or-later
"""The bridge rule on states worked out by hand, and who gets the extra weight."""

from collections.abc import Iterable
from dataclasses import replace
from datetime import date, timedelta

import pytest
from open_engine import Config, MatchType, RatingState

from open_evaluation.simulations.bridges import (
    LEAST_MATCHES,
    Extra,
    PoolEngine,
    flag_bridges,
    is_bridge,
    spread_extra,
)
from open_evaluation.simulations.league import night_date
from open_evaluation.simulations.pool_leagues import (
    Game,
    LinkWorld,
    Meeting,
    Place,
    Season,
)

V1 = Config.published("v1")
DAY = date(2026, 3, 2)
A, B = ("a1", "a2"), ("b1", "b2")
SHORT = Season(nights=9, event=5, thrown=2)


def state(
    contacts: Iterable[str], *, matches: int = 5, met: date = DAY, opponents: Iterable[str] = ()
) -> RatingState:
    return RatingState(
        3.5,
        0.3,
        matches_played=matches,
        partners=dict.fromkeys(contacts, met),
        opponents=dict.fromkeys(opponents, met),
    )


def flagged(states: dict[str, RatingState | None], on: date = DAY) -> bool:
    return is_bridge(states, A, B, on, 365)


def four(a: Iterable[str], b: Iterable[str]) -> dict[str, RatingState | None]:
    """Both players of a team have the same contacts."""
    return {"a1": state(a), "a2": state(a), "b1": state(b), "b2": state(b)}


def test_pools_without_a_common_contact_are_bridged_and_one_pool_is_not() -> None:
    assert flagged(four("wx", "yz"))
    assert not flagged(four("wxyz", "wxyz"))


def test_exactly_half_is_no_bridge() -> None:
    assert not flagged(four("wx", "xy"))
    # 1/3, 2/3, 1 and 0 of three contacts each.
    states = {"a1": state("stu"), "a2": state("vwx"), "b1": state("svwx"), "b2": state("tuyz")}
    assert not flagged(states)
    # One contact fewer in common.
    states["b2"] = state("tryz")
    assert flagged(states)


def test_the_overlap_is_a_share_of_the_smaller_number_of_contacts() -> None:
    # One of two contacts is shared, whatever the opponents know beside it.
    assert not flagged(four("wx", "xabcdefgh"))
    assert flagged(four("vwx", "xabcdefgh"))


def test_the_mean_is_over_the_four_pairs_and_not_over_the_teams() -> None:
    states = {"a1": state("s"), "a2": state("tuvw"), "b1": state("sxyzt"), "b2": state("xyzkl")}
    # 1, 0, 1/4 and 0.
    assert flagged(states)
    states["b2"] = state("skl")
    # 1, 1, 1/4 and 0 are above 2.
    assert not flagged(states)


def test_the_four_players_are_no_contacts() -> None:
    # Without the four, the pools share nothing.
    assert flagged(four(["w", "b1", "b2", "a1", "a2"], ["y", "a1", "a2", "b1", "b2"]))
    # Without them, two of a's contacts are left, and one is shared.
    assert not flagged(four(["w", "x", "b1", "a2"], ["x", "y", "a1"]))


def test_no_contact_left_counts_as_a_full_overlap() -> None:
    states = four("wx", "yz")
    states["a1"] = state(["a2", "b1"])
    # 1, 1, 0 and 0 are exactly half.
    assert not flagged(states)
    states["a1"] = state("wx")
    states["b1"] = state([])
    assert not flagged(states)
    states["b1"] = state("yz")
    assert flagged(states)


def test_partners_and_opponents_are_contacts() -> None:
    states = four("wx", "yz")
    for player in A:
        states[player] = state("w", opponents="x")
    for player in B:
        states[player] = state("x", opponents="w")
    assert not flagged(states)


@pytest.mark.parametrize(("days", "bridge"), [(365, False), (366, True)])
def test_a_contact_counts_up_to_the_last_day_of_the_window(days: int, bridge: bool) -> None:
    met = DAY - timedelta(days=days)
    states = four("wx", "yz")
    for player in (*A, *B):
        # The shared contact is old, and there is one of each pool from today.
        own = states[player]
        own.opponents["s"] = met
        del own.partners["x" if player in A else "z"]
    assert flagged(states) is bridge


def test_the_later_meeting_counts_for_a_partner_who_was_an_opponent_too() -> None:
    states = four("wx", "yz")
    old = DAY - timedelta(days=400)
    for player in (*A, *B):
        states[player].partners |= {"s": old, "t": old}
        states[player].opponents |= {"s": DAY, "t": DAY}
    assert not flagged(states)


def test_each_player_needs_five_counted_matches() -> None:
    assert LEAST_MATCHES == 5
    for player in (*A, *B):
        states = four("wx", "yz")
        states[player] = state("wx" if player in A else "yz", matches=4)
        assert not flagged(states)
        states[player] = None
        assert not flagged(states)


# On played leagues


def game(night: int, sequence: int, team_a: tuple[str, str], team_b: tuple[str, str]) -> Game:
    return Game(night, Place.INSIDE, sequence, team_a, team_b, (11, 7))


def test_the_engine_is_asked_before_it_hears_of_the_match() -> None:
    league = LinkWorld("x").play(3, 0, SHORT)
    flags = flag_bridges(league.games, V1)
    live = PoolEngine(V1)
    expected = []
    for each in league.games:
        if each.sequence is None:
            expected.append(False)
            continue
        states = {player: live.state(player) for player in each.players}
        expected.append(
            is_bridge(states, each.team_a, each.team_b, night_date(each.night - 1), 365)
        )
        live.enter(each)
    assert list(flags) == expected
    across = [flag for flag, g in zip(flags, league.games, strict=True) if g.place is Place.ACROSS]
    # The first meetings of two pools are all bridges.
    assert across[:3] == [True] * 3


def two_pools_of_four(rounds: int) -> list[Game]:
    """Everybody meets everybody of their own pool."""
    return [
        game(night, at, (f"{pool}1", f"{pool}{mate}"), (f"{pool}{others[0]}", f"{pool}{others[1]}"))
        for night in range(1, rounds + 1)
        for at, pool in enumerate("ab")
        for mate in [2 + night % 3]
        for others in [[number for number in (2, 3, 4) if number != mate]]
    ]


def test_the_match_itself_is_not_among_the_five() -> None:
    meeting = game(10, 0, A, B)
    assert not flag_bridges([*two_pools_of_four(4), meeting], V1)[-1]
    assert flag_bridges([*two_pools_of_four(5), meeting], V1)[-1]


def test_a_match_counts_for_the_next_one_of_its_night() -> None:
    night = [
        game(10, 0, ("a1", "a2"), ("b1", "b2")),
        game(10, 1, ("a3", "a4"), ("b3", "b4")),
        game(10, 2, ("a1", "a3"), ("b1", "b3")),
    ]
    assert flag_bridges([*two_pools_of_four(5), *night], V1)[-3:] == (True, True, False)
    # Each pair of opponents then shares 2 of 3 contacts. After one match only 5/3 of 4 are left.
    assert flag_bridges([*two_pools_of_four(5), night[0], night[2]], V1)[-1]


def test_two_matches_without_a_common_player_give_the_same_flags_in_either_order() -> None:
    league = LinkWorld("x").play(3, 1, SHORT)
    flags = dict(zip(league.games, flag_bridges(league.games, V1), strict=True))
    swapped = list(league.games)
    changed = 0
    for at in range(0, len(swapped) - 1, 2):
        one, two = swapped[at : at + 2]
        if one.night == two.night and not {*one.players} & {*two.players}:
            swapped[at : at + 2] = two, one
            changed += 1
    assert changed > 50 and any(flags.values())
    # The sequence stays with its match, and says nothing to the engine in live mode.
    again = dict(zip(swapped, flag_bridges(swapped, V1), strict=True))
    assert again == flags


def test_the_flags_do_not_depend_on_the_weights_or_the_scores() -> None:
    league = LinkWorld("x").play(3, 0, SHORT)
    flags = flag_bridges(league.games, V1)
    assert any(flags)
    heavy = replace(V1, win_weight=1.0, match_weights={**V1.match_weights, MatchType.LEAGUE: 2.7})
    assert flag_bridges(league.games, heavy) == flags
    turned = [replace(g, score=g.score[::-1]) for g in league.games]
    assert flag_bridges(turned, V1) == flags


# Who gets the extra weight

N, X, E = Place.INSIDE, Place.ACROSS, Place.EXHIBITION


def season(*kinds: tuple[Place, bool]) -> tuple[list[Game], tuple[bool, ...]]:
    games = [Game(1, place, None if place is E else 0, A, B, (11, 5)) for place, _ in kinds]
    return games, tuple(flag for _, flag in kinds)


def test_bridges_are_paid_back_one_by_one_over_the_next_matches_inside_a_pool() -> None:
    games, flags = season(
        (N, False),  # nothing is owed yet
        (X, True),
        (E, False),
        (X, True),
        (N, True),  # a bridge inside a pool is a bridge
        (X, False),  # neither a bridge nor inside a pool
        (N, False),
        (N, False),
        (X, True),
        (N, False),
        (N, False),
        (N, False),
        (X, True),
    )
    given, left = spread_extra(Extra.CONTROL, games, flags)
    assert [at for at, extra in enumerate(given) if extra] == [6, 7, 9, 10]
    assert left == 1
    assert spread_extra(Extra.RULE, games, flags) == (flags, 0)
    given, left = spread_extra(Extra.TRUE, games, flags)
    assert [at for at, extra in enumerate(given) if extra] == [1, 3, 5, 8, 12] and left == 0
    assert spread_extra(Extra.NONE, games, flags) == ((False,) * 13, 0)


def test_the_extra_weight_only_changes_the_weight() -> None:
    cfg = replace(V1, match_weights={**V1.match_weights, MatchType.TOURNAMENT: 1.8})
    live = PoolEngine(cfg)
    own = game(1, 0, A, B)
    assert live.enter(own).effective_weight == 0.9
    result = live.enter(replace(own, sequence=1), extra=True)
    assert result.effective_weight == 1.8 and result.counted
    assert live.state("a1").verified_matches_played == live.state("a1").matches_played == 2


def test_an_exhibition_is_never_entered() -> None:
    with pytest.raises(ValueError):
        PoolEngine(V1).enter(Game(1, E, None, A, B, (11, 5)))


def test_a_fed_player_and_a_loose_pool_can_be_flagged() -> None:
    fed = LinkWorld("fed", meeting=Meeting.FED).play(3, 0, SHORT)
    flags = flag_bridges(fed.games, V1)
    assert any(f for f, g in zip(flags, fed.games, strict=True) if g.place is X)
    loose = LinkWorld("loose", meeting=Meeting.NEVER).play(3, 0, Season())
    assert any(flag_bridges(loose.games, V1))


def test_a_season_longer_than_the_window_forgets_the_oldest_contacts() -> None:
    live = PoolEngine(V1)

    def meet(night: int, others: dict[str, str]) -> None:
        """Each of the four plays five matches with the same three others."""
        for at, (player, (partner, one, two)) in enumerate(others.items()):
            for number in range(5):
                pairing = (player, partner), (one, two)
                live.enter(Game(night, Place.INSIDE, 5 * at + number, *pairing, (11, 7)))

    meet(1, dict.fromkeys((*A, *B), "xyz"))
    meet(30, dict(zip((*A, *B), ("cde", "fgh", "ijk", "lmn"), strict=True)))

    def flags(night: int) -> bool:
        return live.flags(Game(night, Place.INSIDE, 0, A, B, (11, 7)))

    # 52 weeks are 364 days, and the shared half still counts. A week later it is over.
    assert not flags(53)
    assert flags(54)
