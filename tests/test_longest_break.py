# SPDX-License-Identifier: AGPL-3.0-or-later
"""The longest break among the four players of a match, by hand (METHOD.md, section 11)."""

from dataclasses import replace

import pytest
from open_engine import Config, GameFormat, Match, RatingFormat, ScoringType

from conftest import engine_match, match_id
from open_evaluation.breaks import GROUPS, group_of
from open_evaluation.eligibility import with_longest_break
from score_data import CFG

SINGLES = {"rating_format": RatingFormat.SINGLES, "a": (1,), "b": (3,)}


def longest(*ledger: Match, cfg: Config = CFG) -> int | None:
    """The longest break of match 100, which all the others are before or beside."""
    found = {match.match_id: days for match, days in with_longest_break(ledger, cfg)}
    assert len(found) == len(ledger)
    return found[match_id(100)]


def test_every_match_comes_in_order_of_play() -> None:
    ledger = [engine_match(3, day=9), engine_match(1, day=0), engine_match(2, day=4)]
    found = [(match.match_id, days) for match, days in with_longest_break(ledger, CFG)]
    assert found == [(match_id(1), None), (match_id(2), 4), (match_id(3), 5)]


def test_a_second_match_on_one_day_has_no_break() -> None:
    assert longest(engine_match(1, day=5), engine_match(100, day=5)) == 0


def test_the_last_earlier_match_counts_and_not_the_first() -> None:
    assert longest(*(engine_match(n, day=10 * n) for n in range(4)), engine_match(100, day=33)) == 3


def test_the_player_who_was_away_longest_decides() -> None:
    """Players 1 to 3 played 2, 10 and 5 days before, and player 4 played 40 days before."""
    ledger = [
        engine_match(1, day=0, a=(1, 2), b=(3, 4)),
        engine_match(2, day=30, a=(1, 2), b=(5, 6)),
        engine_match(3, day=35, a=(1, 3), b=(5, 6)),
        engine_match(4, day=38, a=(1, 7), b=(5, 6)),
    ]
    assert longest(*ledger, engine_match(100, day=40)) == 40


def test_a_player_without_an_earlier_match_has_no_break() -> None:
    assert longest(engine_match(1), engine_match(100, day=5, b=(3, 5))) is None


def test_another_format_does_not_end_a_break() -> None:
    singles = engine_match(2, day=8, **SINGLES)
    assert longest(engine_match(1), singles, engine_match(100, day=10)) == 10


def test_a_rally_match_of_the_format_ends_a_break() -> None:
    rally = engine_match(2, day=8, games=((21, 15),))
    rally = replace(rally, game_format=GameFormat(ScoringType.RALLY, 21, 2))
    assert longest(engine_match(1), rally, engine_match(100, day=10)) == 2


@pytest.mark.parametrize(("feeds", "expected"), [(True, 2), (False, 10)])
def test_a_category_match_counts_for_its_parent_when_the_settings_say_so(
    feeds: bool, expected: int
) -> None:
    mixed = engine_match(2, day=8, rating_format=RatingFormat.MIXED_DOUBLES)
    cfg = replace(CFG, category_feeds_parent=feeds)
    assert longest(engine_match(1), mixed, engine_match(100, day=10), cfg=cfg) == expected


def test_a_match_of_the_parent_does_not_count_for_a_category() -> None:
    mixed = {"rating_format": RatingFormat.MIXED_DOUBLES}
    ledger = [engine_match(1, **mixed), engine_match(2, day=8)]
    assert longest(*ledger, engine_match(100, day=10, **mixed)) == 10


@pytest.mark.parametrize(
    ("first", "last", "name"),
    [
        (0, 7, "0 to 7"),
        (8, 14, "8 to 14"),
        (15, 30, "15 to 30"),
        (31, 60, "31 to 60"),
        (61, 90, "61 to 90"),
        (91, 180, "91 to 180"),
        (181, 365, "181 to 365"),
        (366, 4000, "over 365"),
    ],
)
def test_a_group_holds_both_its_edges(first: int, last: int, name: str) -> None:
    assert (group_of(first), group_of(last)) == (name, name)
    assert name in GROUPS


def test_there_are_eight_groups() -> None:
    assert len(GROUPS) == len(set(GROUPS)) == 8
