# SPDX-License-Identifier: AGPL-3.0-or-later
"""The made-up matches on which two engines are compared: how many there are of each kind.

An engine could differ on a kind that is not among them, and the comparison would not see it.
"""

import hashlib
from collections import Counter
from datetime import date

import pytest
from open_engine import (
    Config,
    GameFormat,
    Match,
    MatchType,
    RatingEngine,
    RatingFormat,
    ScoringType,
)

from open_evaluation.dataset import parse_matches
from open_evaluation.label_matches import made_up_matches
from test_release import RELEASE

# Every record of a label change names this. When the matches change on purpose, it changes too.
SHA256 = "0861bf6a3cb6155d60c98a17da3cadde888cafd139099945be3f561f7226c9fe"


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
    of_each = {
        MatchType.LEAGUE: 1783,
        MatchType.TOURNAMENT: 411,
        MatchType.REC_VERIFIED: 366,
        MatchType.SELF_REPORTED: 650,
    }
    to_the_ends = {
        (RatingFormat.DOUBLES, MatchType.TOURNAMENT): 240,
        (RatingFormat.SINGLES, MatchType.TOURNAMENT): 336,
    }
    assert kinds == Counter(to_the_ends) + Counter(
        {
            (form, kind): number
            for form in (RatingFormat.DOUBLES, RatingFormat.SINGLES)
            for kind, number in of_each.items()
        }
    )


def test_the_formats_of_the_games(ledger: list[Match]) -> None:
    side_out, rally = ScoringType.SIDE_OUT, ScoringType.RALLY
    assert Counter(match.game_format for match in ledger) == {
        GameFormat(side_out, 11): 3220,
        GameFormat(side_out, 15): 458,
        GameFormat(side_out, 21): 1032,
        GameFormat(rally, 11): 458,
        GameFormat(rally, 15): 458,
        GameFormat(rally, 21): 458,
        GameFormat(side_out, 11, win_by=1): 456,
        GameFormat(rally, 21, cap=25): 456,
    }
    lengths = Counter((match.best_of, len(match.games)) for match in ledger)
    assert lengths == {(1, 1): 6324, (3, 2): 604, (3, 3): 28, (5, 4): 24, (5, 5): 16}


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
        RatingFormat.DOUBLES: 109,
        RatingFormat.SINGLES: 96,
    }
    assert len({player for player, _ in last}) == 208


def test_the_engine_declines_repeats_and_what_one_team_confirmed(ledger: list[Match]) -> None:
    engine = RatingEngine(Config.published(RELEASE.parameter_set))
    declined = [match for match in ledger if not engine.record(match).counted]
    both = Counter((match.rating_format, len(match.confirmed_by)) for match in declined)
    assert both == {
        (form, teams): number
        for form in (RatingFormat.DOUBLES, RatingFormat.SINGLES)
        for teams, number in ((2, 2), (1, 1))
    }


def test_ratings_reach_both_ends_of_the_scale(ledger: list[Match]) -> None:
    cfg = Config.published(RELEASE.parameter_set)
    engine = RatingEngine(cfg)
    at_an_end = Counter()
    for match in ledger:
        engine.record(match)
        for player in (*match.team_a, *match.team_b):
            state = engine.players[player].ratings.get(match.rating_format)
            if state is not None and state.rating in (cfg.min_rating, cfg.max_rating):
                at_an_end[state.rating] += 1
    assert at_an_end[cfg.min_rating] > 5 and at_an_end[cfg.max_rating] > 5
