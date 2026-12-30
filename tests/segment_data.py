# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invented cycles with clubs, rating bands and match types that a test chooses."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from itertools import count

import pytest
from open_engine import Match, MatchType

from conftest import engine_match, match_id
from few_matches import plan
from open_evaluation import segment_groups
from open_evaluation.cycle_data import CycleData
from open_evaluation.cycle_plan import Rule
from open_evaluation.dataset import MatchRecord, SubmittedVia
from open_evaluation.engine_run import Prediction
from score_data import cycle_of, records_of

# Four players each. Everybody has five matches before the window.
GROUPS = 10


@dataclass(frozen=True)
class Played:
    """A match of the window. A chance of None means that this side declined it.

    A day of None spreads the matches over the 30 days of the window.
    """

    kind: MatchType = MatchType.LEAGUE
    club: str | None = None
    rating: float = 3.7
    chance: float = 0.7
    candidate: float | None = 0.6
    default: float | None = 0.55
    won: bool = True
    submitter: str | None = "A"
    day: int | None = None


def club(number: int) -> str:
    return f"C-TEST-{number:04d}"


def cycle(played: Sequence[Played], rule: Rule = "parameter-set") -> CycleData:
    """A cycle in which exactly these matches are scored, in this order.

    The expected shares have the favourites of the chances. Those of the three systems always
    differ, because one gets counts only when a few of its shares alone do.
    """
    history = [
        engine_match(10 * group + n, day=n, a=_team(group, 0), b=_team(group, 1))
        for group in range(GROUPS)
        for n in range(5)
    ]
    window = [_match(number, one) for number, one in enumerate(played)]
    data = cycle_of([*history, *window])
    records = [record_as(one, match_of(played, one.match.match_id)) for one in data.records]
    sides = {
        "locked": {one.match_id: Prediction(one.match_id, 0.6, 0.6) for one in history},
        "default": {},
        "candidate": {},
    }
    for number, one in enumerate(played):
        name = match_id(1000 + number)
        for side, chance, shift in (
            ("locked", one.chance, 0),
            ("default", one.default, 0.01),
            ("candidate", one.candidate, 0.02),
        ):
            if chance is not None:
                share = (0.55 if chance > 0.5 else 0.45) + shift
                sides[side][name] = Prediction(name, share, chance)
    data = replace(data, records=tuple(records), scored=data.eligible_window, plan=plan(rule))
    assert len(data.scored) == len(played)
    return replace(data, **sides | ({"candidate": None} if rule == "none" else {}))


def match_of(played: Sequence[Played], name: str) -> Played | None:
    """What was chosen for the match of this code, or None for one before the window."""
    number = int(name[-4:]) - 1000
    return played[number] if number >= 0 else None


def _team(group: int, team: int) -> tuple[int, int]:
    first = 4 * group + 2 * team
    return first + 1, first + 2


def _match(number: int, one: Played) -> Match:
    group = number % GROUPS
    return engine_match(
        1000 + number,
        day=11 + number % 30 if one.day is None else one.day,
        a=_team(group, 0),
        b=_team(group, 1),
        games=((11, 5),) if one.won else ((5, 11),),
        match_type=one.kind,
    )


def record_as(record: MatchRecord, one: Played | None) -> MatchRecord:
    if one is None:
        return record
    if one.submitter is None:
        app = {"submitted_via": SubmittedVia.APP, "submitter": "S-test", "submitter_team": None}
        return replace(record, club=one.club, **app)
    team = record.match.team_a if one.submitter == "A" else record.match.team_b
    return replace(record, club=one.club, submitter=team[0], submitter_team=one.submitter)


def rate_as_chosen(
    monkeypatch: pytest.MonkeyPatch, cycles: Iterable[tuple[CycleData, Sequence[Played]]]
) -> None:
    """Give each match of these cycles the rating that the test chose, in place of a replay."""
    chosen = {
        id(data): {match.match_id: match_of(played, match.match_id).rating for match in data.scored}
        for data, played in cycles
    }
    monkeypatch.setattr(segment_groups, "ratings_before", lambda data: chosen[id(data)])


def many_submitters(data: CycleData) -> CycleData:
    """The same submitting teams, with twenty players who submitted for them."""
    turn = count()
    records = [
        one if one.submitter_team is None else replace(one, submitter=f"S-test{next(turn) % 20}")
        for one in data.records
    ]
    return replace(data, records=tuple(records))


def with_newer(data: CycleData, number: int, submitted: int) -> CycleData:
    """The cycle with so many more matches of players who never played, which are not scored.

    Players submitted the first of them and an app the rest.
    """
    newer = [
        engine_match(
            5000 + n,
            day=12 + n % 20,
            a=(100 + 4 * n, 101 + 4 * n),
            b=(102 + 4 * n, 103 + 4 * n),
        )
        for n in range(number)
    ]
    more = [
        one
        if place < submitted
        else replace(one, submitted_via=SubmittedVia.APP, submitter="S-test", submitter_team=None)
        for place, one in enumerate(records_of(newer))
    ]
    extra = {match.match_id: Prediction(match.match_id, 0.6, 0.7) for match in newer}
    sides = {side: {**getattr(data, side), **extra} for side in ("locked", "default")}
    if data.candidate is not None:
        sides["candidate"] = {**data.candidate, **extra}
    return replace(data, records=(*data.records, *more), **sides)
