# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invented cycles with singles and rally matches that a test chooses."""

from collections.abc import Mapping, Sequence
from dataclasses import replace

from open_engine import GameFormat, Match, RatingFormat, ScoringType

from conftest import engine_match
from open_evaluation.cycle_data import CycleData, GroupMatches
from open_evaluation.dataset import MatchRecord
from open_evaluation.eligibility import GROUPS, OTHER_GROUPS, SINGLES_FAMILY, Group
from open_evaluation.engine_run import Prediction
from score_data import records_of
from segment_data import Played, cycle, record_as

RALLY = GameFormat(ScoringType.RALLY, 15)


def with_groups(data: CycleData, played: Mapping[Group, Sequence[Played]]) -> CycleData:
    """The cycle with exactly these scored matches of the other groups.

    The expected shares have the favourites of the chances. Those of the two systems always differ,
    because the defaults get counts only when a few of them alone do.
    """
    records, groups = [*data.records], []
    for group in OTHER_GROUPS:
        own = played.get(group, ())
        matches = [_match(group, number, one) for number, one in enumerate(own)]
        records += [_as_record(match, one) for match, one in zip(matches, own, strict=True)]
        locked, default = (
            {
                match.match_id: Prediction(
                    match.match_id, (0.55 if chance > 0.5 else 0.45) + shift, chance
                )
                for match, chance in zip(matches, chances, strict=True)
                if chance is not None
            }
            for shift, chances in (
                (0, [one.chance for one in own]),
                (0.01, [one.default for one in own]),
            )
        )
        old = next(one for one in data.groups if one.group is group)
        every = tuple(matches)
        groups.append(
            replace(old, window=every, eligible=every, scored=every, locked=locked, default=default)
        )
    records.sort(key=lambda one: (one.match.played_on, one.match.match_id))
    return replace(data, records=tuple(records), groups=tuple(groups))


def grouped(
    played: Mapping[Group, Sequence[Played]], doubles: Sequence[Played] = (Played(),) * 40
) -> CycleData:
    """A cycle without a candidate, with these scored matches of side-out doubles beside them."""
    return with_groups(cycle(doubles, "none"), played)


def with_expected(
    data: CycleData, group: Group, *, locked: Sequence[float], default: Sequence[float]
) -> CycleData:
    """The cycle with these expected shares for the scored matches of a group, in their order."""

    def changed(one: GroupMatches) -> GroupMatches:
        if one.group is not group:
            return one
        sides = {
            name: {
                match.match_id: replace(side[match.match_id], expected=share)
                for match, share in zip(one.scored, shares, strict=True)
                if match.match_id in side
            }
            for name, side, shares in (
                ("locked", one.locked, locked),
                ("default", one.default, default),
            )
        }
        return replace(one, **sides)

    return replace(data, groups=tuple(map(changed, data.groups)))


def with_players(data: CycleData, group: Group, many: int) -> CycleData:
    """The cycle in which exactly so many players have the scored matches of a group."""
    codes = [f"P-TEST-{number:04d}" for number in range(8001, 8001 + many)]
    size = 1 if group.formats == SINGLES_FAMILY else 2

    def turned(number: int, match: Match) -> Match:
        """The players take turns, so all of them play when there are enough matches."""
        four = [codes[(2 * size * number + place) % many] for place in range(2 * size)]
        return replace(match, team_a=tuple(four[:size]), team_b=tuple(four[size:]))

    groups, new = [], {}
    for one in data.groups:
        if one.group is group:
            scored = tuple(turned(number, match) for number, match in enumerate(one.scored))
            new = {match.match_id: match for match in scored}
            one = replace(one, window=scored, eligible=scored, scored=scored)
        groups.append(one)
    records = tuple(
        replace(one, match=new.get(one.match.match_id, one.match)) for one in data.records
    )
    return replace(data, records=records, groups=tuple(groups))


def _match(group: Group, number: int, one: Played) -> Match:
    """The players of ten foursomes, or of ten pairs in singles, meet again and again."""
    singles, first = group.formats == SINGLES_FAMILY, 4 * (number % 10)
    rally = group.scoring is ScoringType.RALLY
    games = ((15, 9),) if rally else ((11, 5),)
    return engine_match(
        1000 * (2 + GROUPS.index(group)) + number,
        day=11 + number % 30 if one.day is None else one.day,
        a=(first + 1,) if singles else (first + 1, first + 2),
        b=(first + 3,) if singles else (first + 3, first + 4),
        games=games if one.won else ((games[0][1], games[0][0]),),
        rating_format=RatingFormat.SINGLES if singles else RatingFormat.DOUBLES,
        game_format=RALLY if rally else GameFormat(),
        match_type=one.kind,
    )


def _as_record(match: Match, one: Played) -> MatchRecord:
    [record] = records_of([match])
    return record_as(record, one)
