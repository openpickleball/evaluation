# SPDX-License-Identifier: AGPL-3.0-or-later
"""The made-up matches on which two engines are compared: how many there are of each kind.

An engine could differ on a kind that is not among them, and the comparison would not see it.
"""

import hashlib
from collections import Counter
from datetime import date

import pytest
from open_engine import Config, Match, MatchType, RatingEngine, RatingFormat

from open_evaluation.dataset import parse_matches
from open_evaluation.label_matches import made_up_matches

# Every record of a label change names this. When the matches change on purpose, it changes too.
SHA256 = "cc17905a3ac7bb7c020f5002ebe4a0e5d24337eb2e7d330eb4386823c2c707e1"


@pytest.fixture(scope="module")
def data() -> bytes:
    return made_up_matches()


@pytest.fixture(scope="module")
def ledger(data: bytes) -> list[Match]:
    return [record.match for record in parse_matches(data)]


def test_anyone_can_make_the_same_matches_again(data: bytes) -> None:
    assert hashlib.sha256(data).hexdigest() == SHA256


def test_the_kinds_of_matches(ledger: list[Match]) -> None:
    kinds = Counter((match.rating_format, match.match_type) for match in ledger)
    league, tournament, reported = MatchType.LEAGUE, MatchType.TOURNAMENT, MatchType.SELF_REPORTED
    of_each = {league: 2080, tournament: 480, reported: 646}
    assert kinds == {
        (form, kind): number
        for form in (RatingFormat.DOUBLES, RatingFormat.SINGLES)
        for kind, number in of_each.items()
    }


def test_players_come_back_after_more_than_a_year(ledger: list[Match]) -> None:
    last: dict[tuple[str, RatingFormat], date] = {}
    back = set()
    for match in ledger:
        for player in (*match.team_a, *match.team_b):
            seen = last.get((player, match.rating_format))
            if seen is not None and (match.played_on - seen).days > 365:
                back.add((player, match.rating_format))
            last[player, match.rating_format] = match.played_on
    assert Counter(form for _, form in back) == {
        RatingFormat.DOUBLES: 105,
        RatingFormat.SINGLES: 92,
    }
    assert len({player for player, _ in last}) == 193


def test_the_engine_declines_the_repeats_of_one_foursome_only(ledger: list[Match]) -> None:
    engine = RatingEngine(Config.published("v1"))
    declined = [match for match in ledger if not engine.record(match).counted]
    assert Counter(match.rating_format for match in declined) == {
        RatingFormat.DOUBLES: 2,
        RatingFormat.SINGLES: 2,
    }
    assert len({player for match in declined for player in (*match.team_a, *match.team_b)}) == 4
