# SPDX-License-Identifier: AGPL-3.0-or-later
"""A group of fewer than 20 matches cannot be worked out from the others and the total."""

from collections.abc import Mapping, Sequence
from dataclasses import replace

import pytest
from open_engine import Match, MatchType

from conftest import engine_match
from open_evaluation.engine_run import Prediction
from open_evaluation.information import Information, Measure
from open_evaluation.rows import estimate
from test_information import cycle_with, foursome, informed

KINDS = list(MatchType)  # in the order of the table


def of_table(found: Information, table: str) -> list[Measure]:
    return [one for one in found.measures if one.table == table]


def shown_groups(measures: Sequence[Measure]) -> set[str]:
    """The groups with a value. All the numbers of one group are there, or none is."""
    shown = {one.group for one in measures if one.estimate.value is not None}
    for one in measures:
        parts = (one.estimate.value, one.estimate.two_way, one.estimate.by_date)
        assert all(part is None for part in parts) or one.group in shown
        assert (one.estimate.value is not None) == (one.group in shown)
    return shown


def types_with(counts: Sequence[int]) -> tuple[Information, tuple[Match, ...]]:
    """Scored matches with these counts by match type, each type with chances of its own."""
    ledger = [
        engine_match(100 * place + number, day=11 + number % 9, match_type=kind)
        for place, (kind, count) in enumerate(zip(KINDS, counts, strict=False))
        for number in range(count)
    ]
    chances = {kind: 0.9 - place / 10 for place, kind in enumerate(KINDS)}
    locked = {m.match_id: Prediction(m.match_id, 0.6, chances[m.match_type]) for m in ledger}
    data = cycle_with(ledger, locked=locked, scored=tuple(ledger))
    return informed(data), data.scored


@pytest.mark.parametrize("counts", [(30, 25, 5), (30, 25, 4, 5), (40, 20, 19), (20, 25, 1)])
def test_the_total_less_the_shown_match_types_is_no_small_group(counts: Sequence[int]) -> None:
    found, scored = types_with(counts)
    # The Brier score of the whole scored set is in the report's main table.
    errors = {kind: (0.1 + place / 10) ** 2 for place, kind in enumerate(KINDS)}
    total = estimate(scored, [errors[match.match_type] for match in scored], 20)
    assert total.value is not None
    left, matches = total.value * total.matches, total.matches
    for one in of_table(found, "match_type"):
        if one.measure == "brier" and one.estimate.value is not None:
            left -= one.estimate.value * one.estimate.matches
            matches -= one.estimate.matches
    assert matches >= 20
    small = [errors[kind] for kind, count in zip(KINDS, counts, strict=False) if count < 20]
    for error in small:
        assert left / matches != pytest.approx(error)


@pytest.mark.parametrize(
    ("counts", "shown", "withheld"),
    [
        ((30, 25, 5), {0}, {1}),
        ((30, 25, 4, 5), {0}, {1}),
        # Of equal groups the first in the table goes.
        ((25, 20, 20, 5), {0, 2}, {1}),
        # Together the small groups are not small, or there is none.
        ((30, 25, 10, 10), {0, 1}, set()),
        ((30, 25), {0, 1}, set()),
        # Nothing is left to show.
        ((20, 5), set(), {0}),
        ((5, 6), set(), set()),
    ],
)
def test_the_smallest_shown_group_is_withheld_with_the_small_ones(
    counts: Sequence[int], shown: set[int], withheld: set[int]
) -> None:
    measures = of_table(types_with(counts)[0], "match_type")
    assert shown_groups(measures) == {KINDS[place].value for place in shown}
    # A withheld group is told apart from a small one, and every count stays.
    assert {one.group for one in measures if one.withheld} == {
        KINDS[place].value for place in withheld
    }
    given = {one.group: one.estimate.matches for one in measures}
    assert list(given.values()) == [*counts, 0, 0, 0, 0][:4]


def experience_ledger(turns: Mapping[int, int]) -> list[Match]:
    """Tournament matches of the window: so many foursomes that play so many times each."""
    played = [times for times, foursomes in turns.items() for _ in range(foursomes)]
    return [
        engine_match(
            100 * number + turn,
            day=11 + turn,
            a=foursome(number)[0],
            b=foursome(number)[1],
            match_type=MatchType.TOURNAMENT,
        )
        for number, times in enumerate(played)
        for turn in range(times)
    ]


def test_a_small_experience_group_of_tournaments_takes_the_two_others_with_it() -> None:
    # The groups have 23, 24 and 3 matches.
    found = informed(cycle_with(experience_ledger({6: 3, 2: 12, 1: 8})))
    measures = of_table(found, "live_frozen")
    counts = {one.group: one.estimate.matches for one in measures}
    assert counts == {"0": 23, "1 to 4": 24, "5 or more": 3, "all": 50}
    # The smallest other goes by its size. That is not enough: every frozen call in it is even, so
    # its live score gives its result back, and the total less "1 to 4" would give the 3 matches.
    assert shown_groups(measures) == {"all"}
    assert {one.group for one in measures if one.withheld} == {"0", "1 to 4"}


def test_two_small_experience_groups_take_the_last_one_with_them() -> None:
    # The groups have 3, 12 and 24 matches, and then 4, 16 and 36.
    few, enough = experience_ledger({13: 3}), experience_ledger({14: 4})
    assert shown_groups(of_table(informed(cycle_with(few)), "live_frozen")) == {"all"}
    shown = shown_groups(of_table(informed(cycle_with(enough)), "live_frozen"))
    assert shown == {"5 or more", "all"}


def test_a_total_is_never_withheld() -> None:
    ledger = [replace(one, match_type=MatchType.LEAGUE) for one in experience_ledger({6: 3})]
    found = informed(cycle_with(ledger, scored=tuple(ledger)))
    assert not any(one.withheld for one in found.measures if one.group == "all")
    assert of_table(found, "exact_share")[0].estimate.value is not None
