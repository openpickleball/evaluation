# SPDX-License-Identifier: AGPL-3.0-or-later
"""An even chance of the locked release is known, so it gives nothing away.

The line of a segment counts such a match with one half, whatever happens, and says how many
there are. A bin has it with a chance of exactly 0.5.
"""

import pytest
from open_engine import MatchType

from open_evaluation.segment_groups import segments_of
from segment_data import Played, club, cycle, rate_as_chosen


@pytest.mark.parametrize("even", [0, 1, 19, 20])
def test_a_few_even_chances_hide_no_segment(even: int, monkeypatch: pytest.MonkeyPatch) -> None:
    # Bin 5 has the even calls and forty others, in both of the types.
    chances = [0.5] * even + [0.56] * 40 + [0.72] * 100 + [0.31] * 100
    played = [
        Played(
            kind=MatchType.LEAGUE if n % 3 else MatchType.TOURNAMENT,
            chance=chance,
            rating=3.2 if n % 4 < 2 else 3.7,
            club=club(1) if n % 5 < 3 else None,
            won=n % 7 % 2 > 0,
        )
        for n, chance in enumerate(chances)
    ]
    data = cycle(played)
    rate_as_chosen(monkeypatch, [(data, played)])
    hidden = {one.name: one.hidden for one in segments_of(data).segments if one.matches}
    # Too few of the ten groups of players play without a club.
    assert hidden.pop("no club") == "fewer than 50 matches or 20 players"
    assert hidden == dict.fromkeys(
        ("tournament", "league", "Club 1", "3.0 to 3.5", "3.5 to 4.0"), None
    )
