# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import replace

import pytest
from open_engine import Config, GameFormat, Match, MatchType, RatingFormat, ScoringType

from conftest import engine_match, match_id
from open_evaluation.eligibility import eligible, with_fewest_earlier

CFG = Config.published("v1")


def eligible_ids(ledger: list[Match], cfg: Config = CFG, burn_in: int = 5) -> list[str]:
    return [match.match_id for match in eligible(ledger, cfg, burn_in)]


def test_every_player_needs_five_earlier_matches() -> None:
    ledger = [engine_match(number, day=number) for number in range(1, 8)]
    assert eligible_ids(ledger) == [match_id(6), match_id(7)]
    ledger.append(engine_match(8, day=8, b=(3, 5)))
    assert eligible_ids(ledger) == [match_id(6), match_id(7)]


def test_the_burn_in_can_be_changed() -> None:
    ledger = [engine_match(number, day=number) for number in range(1, 4)]
    assert eligible_ids(ledger, burn_in=0) == [match_id(1), match_id(2), match_id(3)]
    assert eligible_ids(ledger, burn_in=2) == [match_id(3)]


def test_earlier_means_earlier_in_the_order_of_play() -> None:
    ledger = [engine_match(number, sequence=9 - number) for number in range(1, 7)]
    assert eligible_ids(ledger) == [match_id(1)]
    assert eligible_ids(ledger[::-1]) == [match_id(1)]


def test_the_scores_are_never_read() -> None:
    ledger = [engine_match(number, day=number) for number in range(1, 8)]
    without = [replace(match, games=()) for match in ledger]
    assert eligible_ids(without) == eligible_ids(ledger)


@pytest.mark.parametrize(
    "changes",
    [
        {"a": (1,), "b": (3,), "rating_format": RatingFormat.SINGLES},
        {"game_format": GameFormat(scoring=ScoringType.RALLY)},
        {"game_format": GameFormat(win_by=3)},
    ],
)
def test_other_kinds_of_match_are_not_eligible(changes: dict[str, object]) -> None:
    ledger = [engine_match(number, day=number, **changes) for number in range(1, 9)]
    assert eligible_ids(ledger) == []


def test_a_format_the_engine_does_not_accept_is_not_eligible() -> None:
    only_11 = replace(CFG, allowed_game_formats=frozenset({(ScoringType.SIDE_OUT, 11)}))
    long_games = GameFormat(points_to=21)
    ledger = [engine_match(number, day=number, game_format=long_games) for number in range(1, 7)]
    assert eligible_ids(ledger) == [match_id(6)]
    assert eligible_ids(ledger, only_11) == []


@pytest.mark.parametrize(
    "changes",
    [
        {"match_type": MatchType.SELF_REPORTED},
        {"game_format": GameFormat(scoring=ScoringType.RALLY)},
    ],
)
def test_every_row_counts_as_an_earlier_match(changes: dict[str, object]) -> None:
    ledger = [engine_match(number, day=number, **changes) for number in range(1, 6)]
    ledger.append(engine_match(6, day=6))
    assert eligible_ids(ledger) == [match_id(6)]


def test_a_self_reported_match_can_be_eligible() -> None:
    ledger = [engine_match(number, day=number) for number in range(1, 6)]
    ledger.append(engine_match(6, day=6, match_type=MatchType.SELF_REPORTED))
    assert eligible_ids(ledger) == [match_id(6)]


def test_earlier_matches_count_in_their_own_rating_format() -> None:
    mixed = RatingFormat.MIXED_DOUBLES
    ledger = [engine_match(number, day=number) for number in range(1, 6)]
    ledger.append(engine_match(6, day=6, rating_format=mixed))
    assert eligible_ids(ledger) == []


def test_a_category_match_also_counts_for_overall_doubles() -> None:
    mixed, men = RatingFormat.MIXED_DOUBLES, RatingFormat.DOUBLES_MEN
    ledger = [engine_match(number, day=number, rating_format=mixed) for number in range(1, 6)]
    ledger += [engine_match(6, day=6), engine_match(7, day=7, rating_format=men)]
    assert eligible_ids(ledger) == [match_id(6)]
    assert eligible_ids(ledger, replace(CFG, category_feeds_parent=False)) == []


def earlier_counts(ledger: list[Match], cfg: Config = CFG) -> list[int]:
    return [fewest for _, fewest in with_fewest_earlier(ledger, cfg)]


def test_the_player_with_the_fewest_earlier_matches_counts() -> None:
    ledger = [engine_match(number, day=number) for number in range(1, 4)]
    ledger += [engine_match(4, day=4, b=(3, 5)), engine_match(5, day=5, b=(3, 5))]
    assert earlier_counts(ledger) == [0, 1, 2, 0, 1]
    assert earlier_counts(ledger[::-1]) == [0, 1, 2, 0, 1]


def test_earlier_matches_are_those_of_the_rating_format() -> None:
    kinds = [
        RatingFormat.MIXED_DOUBLES,
        RatingFormat.DOUBLES,
        RatingFormat.DOUBLES_MEN,
        RatingFormat.MIXED_DOUBLES,
        RatingFormat.DOUBLES,
    ]
    ledger = [
        engine_match(number, day=number, rating_format=kind) for number, kind in enumerate(kinds)
    ]
    # Every category match is also an earlier match in overall doubles, and not the reverse.
    assert earlier_counts(ledger) == [0, 1, 0, 1, 4]
    assert earlier_counts(ledger, replace(CFG, category_feeds_parent=False)) == [0, 0, 0, 1, 1]
