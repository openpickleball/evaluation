# SPDX-License-Identifier: AGPL-3.0-or-later
"""Wins are whole numbers, so a sum can say whether they are odd or even.

A sum of two counts has the factor 2 or 0 for each match that is in both. If one match alone is
in only one of them, the sum is odd or even with the result of that match.
"""

import random

import pytest
from open_engine import MatchType

from open_evaluation.play_checks import build_play_checks
from open_evaluation.segment_groups import segments_of
from report_data import COUNTS
from segment_data import Played, club, cycle, many_submitters, rate_as_chosen


@pytest.mark.parametrize("won", [True, False])
@pytest.mark.parametrize(("alone", "reason"), [(1, "few_together"), (2, None)])
def test_the_share_gives_way_when_it_gives_one_result(
    alone: int, reason: str | None, won: bool
) -> None:
    # Players submitted all self-reported matches and one more. Their teams and the favourites
    # differ in half of them, so no other sum leaves a few.
    rng = random.Random(5)
    played = [
        *[
            Played(
                kind=MatchType.SELF_REPORTED,
                chance=0.7 if n % 2 else 0.3,
                submitter="A" if n % 4 < 2 else "B",
                won=rng.random() < 0.6,
            )
            for n in range(60)
        ],
        *[Played(won=won) for _ in range(alone)],
        *[Played(chance=0.7 if n % 2 else 0.3, submitter=None) for n in range(100)],
    ]
    data = many_submitters(cycle(played, "none"))
    found = build_play_checks(data, COUNTS).submitting_team
    assert (found.matches, found.withheld) == (60 + alone, reason)


@pytest.mark.parametrize(("alone", "hidden"), [(1, "withheld"), (2, None)])
def test_a_band_gives_way_when_it_gives_one_result(
    alone: int, hidden: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The club and the band share thirty matches. The others of the two are the tournament, but
    # for one. So the club and the band less the tournament have the factor 2 and one 1.
    league, tournament = MatchType.LEAGUE, MatchType.TOURNAMENT
    played = [
        *[Played(league, club(1), 4.2, won=n % 3 > 0) for n in range(30)],
        *[Played(tournament, club(1), 3.7, won=n % 3 > 0) for n in range(30)],
        *[Played(tournament, None, 4.2, won=n % 3 > 0) for n in range(30)],
        *[Played(league, None, 4.2) for _ in range(alone)],
        *[Played(league, None, 3.7, won=n % 3 > 0) for n in range(40)],
    ]
    data = cycle(played)
    rate_as_chosen(monkeypatch, [(data, played)])
    by_name = {one.name: one.hidden for one in segments_of(data).segments}
    assert by_name["Club 1"] is None and by_name["tournament"] is None
    assert by_name["4.0 to 4.5"] == hidden
