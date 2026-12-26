# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which match type, club and rating band each match is in (METHOD.md, section 10)."""

from collections.abc import Sequence
from dataclasses import replace

import pytest
from open_engine import Config, Match, MatchType, RatingFormat, replay

from conftest import engine_match, player
from open_evaluation.segment_groups import Segment, band_of, ratings_before, segments_of
from open_evaluation.standin import generate
from score_data import cycle_of
from segment_data import Played, club, cycle, rate_as_chosen

SMALL_POOL = "fewer than 50 matches or 20 players"


# The rating before a match.


def test_the_rating_is_the_mean_of_the_four_players_just_before_the_match() -> None:
    records = tuple(generate(4)[:900])
    data = replace(cycle_of([records[0].match]), records=records)
    found = ratings_before(data)
    assert len(found) == 900
    for place in (0, 40, 333, 700, 899):
        match = data.ledger[place]
        engine = replay(data.ledger[:place], cfg=data.cfg, as_of=match.played_on)
        players = match.team_a + match.team_b
        states = [engine.players[one].ratings for one in players if one in engine.players]
        ratings = [one[match.rating_format].rating for one in states]
        ratings += [data.cfg.default_rating] * (4 - len(ratings))
        assert found[match.match_id] == pytest.approx(sum(ratings) / 4, abs=1e-12)
    assert len({round(one, 6) for one in found.values()}) > 500


def test_a_new_player_counts_with_the_default_rating_of_the_settings() -> None:
    data = cycle_of([engine_match(1, day=1), engine_match(2, day=12, b=(3, 5))])
    first, second = ratings_before(data).values()
    assert first == 3.5 and second != first
    data = replace(data, cfg=Config.from_dict(data.cfg.to_dict() | {"default_rating": 4.0}))
    assert ratings_before(data)[data.ledger[0].match_id] == 4.0


def test_a_match_of_singles_does_not_move_the_rating_in_doubles() -> None:
    singles = engine_match(1, day=1, a=(1,), b=(3,), rating_format=RatingFormat.SINGLES)
    data = cycle_of([singles, engine_match(2, day=12, games=((11, 0),))])
    assert ratings_before(data)[data.ledger[1].match_id] == 3.5


@pytest.mark.parametrize(
    ("rating", "band"),
    [
        (0.0, "below 3.0"),
        (2.9999999, "below 3.0"),
        (3.0, "3.0 to 3.5"),
        (3.4999999, "3.0 to 3.5"),
        (3.5, "3.5 to 4.0"),
        (4.0, "4.0 to 4.5"),
        (4.4999999, "4.0 to 4.5"),
        (4.5, "4.5 and above"),
        (8.0, "4.5 and above"),
    ],
)
def test_each_lower_edge_of_a_band_is_inside_it(rating: float, band: str) -> None:
    assert band_of(rating) == band


# The segments.


def found(
    monkeypatch: pytest.MonkeyPatch, played: Sequence[Played], kind: str
) -> dict[str, Segment]:
    data = cycle(played)
    rate_as_chosen(monkeypatch, [(data, played)])
    return {one.name: one for one in segments_of(data).segments if one.kind == kind}


def sizes(segments: dict[str, Segment]) -> dict[str, int]:
    return {name: len(one.matches) for name, one in segments.items()}


def test_clubs_are_ranked_by_their_scored_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    played = [
        *[Played(club=club(7))] * 60,
        *[Played(club=club(3))] * 80,
        *[Played(club=club(5))] * 49,
        *[Played(club=club(6))] * 10,
        *[Played()] * 55,
    ]
    clubs = found(monkeypatch, played, "club")
    assert sizes(clubs) == {"Club 1": 80, "Club 2": 60, "other clubs": 59, "no club": 55}
    assert not any("C-TEST" in repr(one.name) for one in clubs.values())


def test_clubs_with_as_many_matches_are_ranked_by_the_order_of_their_codes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Told apart by the candidate's chance. The later code comes first in the window.
    played = [Played(club=club(9), candidate=0.9)] * 50 + [Played(club=club(2))] * 50
    clubs = found(monkeypatch, played, "club")
    data_order = {name: {one.match_id for one in group.matches} for name, group in clubs.items()}
    first = {f"M-TEST-0000-{1000 + number}" for number in range(50, 100)}
    assert data_order["Club 1"] == first


def test_a_club_needs_20_different_players(monkeypatch: pytest.MonkeyPatch) -> None:
    # The matches go round ten groups of four players, so every tenth one is of the same four.
    def of_groups(count: int) -> list[Played]:
        return [Played(club=club(1) if n % 10 < count else club(2)) for n in range(300)]

    assert "Club 1" in found(monkeypatch, of_groups(5), "club")
    clubs = found(monkeypatch, of_groups(4), "club")
    assert sizes(clubs) == {"Club 1": 180, "other clubs": 120, "no club": 0}
    assert clubs["other clubs"].hidden == SMALL_POOL


@pytest.mark.parametrize(
    ("players", "own_row", "hidden"), [(19, False, SMALL_POOL), (20, True, None)]
)
def test_a_club_with_50_matches_needs_its_20th_player(
    players: int, own_row: bool, hidden: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Five groups of four play for the club. With 19 players, one of them stands in for another.
    played = [Played(club=club(1) if n % 10 < 5 else None) for n in range(100)]
    data = cycle(played)
    if players == 19:
        stand_in = {player(17): player(1)}

        def changed(match: Match) -> Match:
            teams = (
                [stand_in.get(one, one) for one in team] for team in (match.team_a, match.team_b)
            )
            team_a, team_b = map(tuple, teams)
            return replace(match, team_a=team_a, team_b=team_b)

        data = replace(
            data,
            records=tuple(replace(one, match=changed(one.match)) for one in data.records),
            scored=tuple(map(changed, data.scored)),
        )
    rate_as_chosen(monkeypatch, [(data, played)])
    clubs = {one.name: one for one in segments_of(data).segments if one.kind == "club"}
    [own] = [one for one in clubs.values() if len(one.matches) == 50 and one.name != "no club"]
    assert len({one for match in own.matches for one in match.team_a + match.team_b}) == players
    assert ("Club 1" in clubs) == own_row
    assert own.name == ("Club 1" if own_row else "other clubs")
    assert own.hidden == hidden


@pytest.mark.parametrize(("count", "hidden"), [(49, SMALL_POOL), (5, SMALL_POOL), (50, None)])
def test_a_pooled_segment_needs_50_matches(
    count: int, hidden: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    played = [Played(club=club(1))] * 100 + [Played()] * count
    # Its results do not follow from the club that is left, because that gives way too.
    assert found(monkeypatch, played, "club")["no club"].hidden == hidden


def test_a_pooled_segment_needs_20_different_players(monkeypatch: pytest.MonkeyPatch) -> None:
    played = [Played(club=club(1) if n % 10 < 6 else None) for n in range(200)]
    clubs = found(monkeypatch, played, "club")
    assert (len(clubs["no club"].matches), clubs["no club"].hidden) == (80, SMALL_POOL)


def test_a_club_qualifies_by_its_scored_matches_and_shows_the_compared_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    played = [
        *[Played(club=club(1))] * 25,
        *[Played(club=club(1), candidate=None)] * 30,
        *[Played(club=club(2))] * 50,
    ]
    clubs = found(monkeypatch, played, "club")
    assert sizes(clubs) == {"Club 1": 25, "Club 2": 50, "other clubs": 0, "no club": 0}


def test_no_match_is_left_out_of_a_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    kinds = list(MatchType)
    played = [
        Played(kinds[n % 3], club(n % 4) if n % 5 else None, 2.8 + (n % 7) * 0.3)
        for n in range(260)
    ]
    data = cycle(played)
    rate_as_chosen(monkeypatch, [(data, played)])
    segments = segments_of(data).segments
    for kind in ("match_type", "club", "rating_band"):
        inside = [m.match_id for one in segments if one.kind == kind for m in one.matches]
        assert sorted(inside) == sorted(match.match_id for match in data.scored)
    names = [one.name for one in segments if one.kind == "match_type"]
    assert names == [kind.value for kind in MatchType]
    names = [one.name for one in segments if one.kind == "rating_band"]
    assert names == ["below 3.0", "3.0 to 3.5", "3.5 to 4.0", "4.0 to 4.5", "4.5 and above"]


def test_the_bin_of_a_match_is_that_of_the_locked_release(monkeypatch: pytest.MonkeyPatch) -> None:
    played = [Played(chance=0.3, candidate=0.8)] * 30 + [Played(chance=0.95, candidate=0.1)] * 40
    league = found(monkeypatch, played, "match_type")["league"]
    assert [(one.index, len(one.matches)) for one in league.bins] == [(3, 30), (9, 40)]


# What is shown.


def test_a_type_or_band_or_bin_with_fewer_than_20_matches_is_a_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    played = [
        *[Played(chance=0.75)] * 60,
        *[Played(chance=0.65)] * 19,
        *[Played(MatchType.TOURNAMENT, rating=4.2)] * 19,
    ]
    data = cycle(played)
    rate_as_chosen(monkeypatch, [(data, played)])
    by_name = {one.name: one for one in segments_of(data).segments}
    assert by_name["tournament"].hidden == by_name["4.0 to 4.5"].hidden == "fewer than 20"
    assert [one.hidden for one in by_name["tournament"].bins] == ["fewer than 20"]
    assert by_name["no club"].hidden is None
    # The league is all the matches but the nineteen, so it gives way as a whole.
    assert by_name["league"].hidden == "withheld"
    assert {one.hidden for one in by_name["league"].bins} == {"withheld", "fewer than 20"}
    # An empty segment has nothing to hide.
    assert by_name["self_reported"].hidden is None
    assert by_name["self_reported"].bins == ()


def test_a_band_gives_way_to_a_club(monkeypatch: pytest.MonkeyPatch) -> None:
    # The band is the club and seven more matches.
    played = [
        *[Played(club=club(1), rating=4.2)] * 60,
        *[Played(rating=4.2)] * 7,
        *[Played(rating=3.7)] * 70,
    ]
    data = cycle(played)
    rate_as_chosen(monkeypatch, [(data, played)])
    by_name = {one.name: one for one in segments_of(data).segments}
    assert by_name["Club 1"].hidden is None and by_name["no club"].hidden is None
    assert by_name["4.0 to 4.5"].hidden == by_name["3.5 to 4.0"].hidden == "withheld"


def test_an_even_call_counts_for_no_favourite(monkeypatch: pytest.MonkeyPatch) -> None:
    # Fifteen matches have a favourite, and their share won would be told by the line.
    played = [
        *[Played(chance=0.5)] * 45,
        *[Played(chance=0.7)] * 15,
        *[Played(MatchType.TOURNAMENT, chance=0.8)] * 60,
    ]
    types = found(monkeypatch, played, "match_type")
    # The table of match types on main shows this accuracy already, and so gives it away.
    assert types["tournament"].hidden is None
    bands = [
        *[Played(chance=0.5, rating=3.2)] * 45,
        *[Played(chance=0.7, rating=3.2)] * 15,
        *[Played(chance=0.7, rating=3.7)] * 60,
    ]
    assert found(monkeypatch, bands, "rating_band")["3.0 to 3.5"].hidden == "withheld"
