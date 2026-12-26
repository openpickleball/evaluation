# SPDX-License-Identifier: AGPL-3.0-or-later
"""The search for a sum of rows that leaves 1 to 19 matches."""

import random
from collections import Counter
from collections.abc import Sequence

import pytest

from open_evaluation import few_sums
from set_algebra import few_apart
from signed_sums import few_left, light_sum


def gives_a_few(new: Sequence[int], given: Sequence[Sequence[int]]) -> bool:
    """The search, on rows with one factor for each match in the same order."""
    named = [{f"match {n}": one for n, one in enumerate(row)} for row in (new, *given)]
    return few_sums.gives_a_few(named[0], named[1:])


def ones(*groups: tuple[int, int]) -> list[int]:
    """A row that is made of runs of matches with one factor each."""
    return [factor for factor, count in groups for _ in range(count)]


@pytest.mark.parametrize(
    ("count", "found"), [(0, False), (1, True), (19, True), (20, False), (40, False)]
)
def test_a_group_and_the_total_give_the_rest(count: int, found: bool) -> None:
    total, group = ones((1, 40 + count)), ones((1, 40), (0, count))
    assert gives_a_few(group, [total]) is found


@pytest.mark.parametrize(("count", "found"), [(1, True), (19, True), (20, False)])
def test_a_row_can_have_too_few_matches_itself(count: int, found: bool) -> None:
    assert gives_a_few(ones((1, count), (0, 50)), []) is found


def test_an_empty_row_gives_nothing() -> None:
    assert not gives_a_few(ones((0, 50)), [ones((1, 5), (0, 45))])


def test_a_factor_of_minus_one_can_be_what_gives_a_few() -> None:
    # The sum and the difference of these two both leave twenty. Twice the first does not help.
    total = ones((1, 60))
    signs = ones((1, 40), (-1, 20))
    assert not gives_a_few(signs, [total])
    # Here the matches with -1 are few, and the sum of the two rows leaves only the others.
    assert gives_a_few(ones((1, 40), (-1, 19)), [ones((1, 59))])


def test_a_few_that_the_given_rows_have_already_are_not_held_against_a_row() -> None:
    small = ones((1, 5), (0, 95))
    assert not gives_a_few(ones((0, 5), (1, 45), (0, 50)), [small])
    assert not gives_a_few(small, [small])
    # A row of forty that has four of the five tells something new of them.
    assert gives_a_few(ones((0, 1), (1, 4), (0, 95)), [small])


def test_three_rows_are_needed_for_some() -> None:
    a, b = ones((1, 40), (0, 80)), ones((0, 40), (1, 40), (0, 40))
    both = ones((1, 80), (1, 7), (0, 33))
    assert not gives_a_few(a, [b])
    assert not gives_a_few(both, [b])
    assert gives_a_few(both, [a, b])


def random_rows(rng: random.Random) -> list[list[int]]:
    """Rows over a few cells of matches, some of which are small."""
    sizes = [rng.choice((1, 3, 8, 12, 19, 20, 30)) for _ in range(rng.randint(2, 8))]
    factors = rng.choice(((0, 1), (0, 1, -1), (0, 0, 1)))
    return [
        ones(*((rng.choice(factors), size) for size in sizes)) for _ in range(rng.randint(1, 6))
    ]


def test_it_agrees_with_a_search_through_every_small_group() -> None:
    rng, seen = random.Random(15), Counter()
    for _ in range(1500):
        new, *given = random_rows(rng)
        found = gives_a_few(new, given)
        assert found is few_left([new], given), (new, given)
        seen[found] += 1
        if not any(-1 in row for row in (new, *given)):
            sets = [frozenset(n for n, one in enumerate(row) if one) for row in (new, *given)]
            assert found is (few_apart(sets[:1], sets[1:]) is not None)
            seen["sets"] += 1
    assert min(seen[True], seen[False], seen["sets"]) >= 300


def test_the_quick_search_of_the_tests_finds_the_same() -> None:
    rng, seen = random.Random(16), Counter()
    for _ in range(300):
        new, *given = random_rows(rng)
        found = light_sum([new], given, rng, tries=12) is not None
        assert found is few_left([new], given), (new, given)
        seen[found] += 1
    assert min(seen[True], seen[False]) >= 60


def test_a_share_beside_many_groups_needs_a_short_search(monkeypatch: pytest.MonkeyPatch) -> None:
    """Of the matches of one cell, a sum can lack those of one team or the other, never both."""
    rng = random.Random(15)
    # Every match is in one group of each of four tables, and each group has a row.
    tables = [[rng.randrange(count) for _ in range(420)] for count in (4, 7, 4, 9)]
    given = [[int(one == group) for one in table] for table in tables for group in set(table)]
    monkeypatch.setattr(few_sums, "_MOST_STEPS", 20)
    assert not gives_a_few([rng.choice((1, -1)) for _ in range(420)], given)


def test_a_search_that_gets_too_long_answers_yes(monkeypatch: pytest.MonkeyPatch) -> None:
    rng = random.Random(3)
    rows = [[rng.choice((0, 1)) for _ in range(60)] for _ in range(5)]
    new, given = ones((1, 60)), rows
    assert not gives_a_few(new, given)
    monkeypatch.setattr(few_sums, "_MOST_STEPS", 3)
    assert gives_a_few(new, given)
