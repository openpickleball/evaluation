# SPDX-License-Identifier: AGPL-3.0-or-later
"""The search over the batches of several cycles gives the answer of one search over everything."""

import random
from collections import Counter
from types import ModuleType

import pytest

from open_evaluation import few_batches, few_sums
from open_evaluation.few_batches import Batch, fewest_left, leaves_a_few
from open_evaluation.few_sums import Factors, gives_a_few, is_a_sum


def codes(cycle: int, first: int, many: int) -> Factors:
    return {f"{cycle}-{number}": 1 for number in range(first, first + many)}


def one_search(new: Batch, rows: dict[int, list[Factors]], batches: list[Batch]) -> bool:
    """All rows of all cycles together, as few_sums.py takes them."""

    def joint(batch: Batch) -> Factors:
        return {match: factor for own in batch.values() for match, factor in own.items()}

    given = [row for own in rows.values() for row in own]
    return gives_a_few(joint(new), [*given, *map(joint, batches)])


def random_case(rng: random.Random) -> tuple[Batch, dict[int, list[Factors]], list[Batch]]:
    """Cycles whose matches are in groups of a few sizes, and batches of whole groups.

    The rows of a cycle are over groups of its groups, and some cut one.
    """
    cycles = range(1, rng.choice((2, 3, 4)) + 1)
    names = range(rng.choice((2, 3, 4)))
    parts: dict[int, dict[int, Factors]] = {}
    rows: dict[int, list[Factors]] = {}
    for cycle in cycles:
        sizes = [rng.choice((0, 1, 4, 7, 12, 19, 22)) for _ in names]
        firsts = [sum(sizes[:place]) for place in names]
        parts[cycle] = {n: codes(cycle, firsts[n], sizes[n]) for n in names if sizes[n]}
        shown = codes(cycle, sum(sizes), 25)
        rows[cycle] = [shown] if rng.random() < 0.5 else []
        for _ in range(rng.choice((1, 1, 2, 3))):
            row = dict(shown) if rng.random() < 0.7 else {}
            for own in parts[cycle].values():
                if rng.random() < 0.7:
                    kept = len(own) if rng.random() < 0.7 else rng.randint(0, len(own))
                    row |= dict.fromkeys([*own][:kept], 1)
            rows[cycle].append(row)
    found: list[Batch] = []
    for name in names:
        waits: dict[int, Factors] = {}
        for cycle in cycles:
            if name in parts[cycle]:
                waits[cycle] = parts[cycle][name]
                if rng.random() < 0.3:
                    found.append(waits)
                    waits = {}
        if waits:
            found.append(waits)
    rng.shuffle(found)
    new, *batches = found or [{1: codes(1, 0, 25)}]
    return new, rows, batches[: rng.randint(0, len(batches))]


@pytest.mark.parametrize("part", range(4))
def test_it_answers_like_one_search_over_everything(part: int) -> None:
    seen: Counter[bool] = Counter()
    for seed in range(250 * part, 250 * (part + 1)):
        new, rows, batches = random_case(random.Random(seed))
        expected = one_search(new, rows, batches)
        assert leaves_a_few(new, rows, batches) == expected, seed
        seen[expected] += 1
    assert min(seen[True], seen[False]) >= 50, seen


def test_the_fewest_matches_that_a_sum_can_leave() -> None:
    every, large = codes(1, 0, 200), codes(1, 0, 60)
    for small in (0, 1, 7, 18, 19, 20, 30):
        new = codes(1, 0, 60 + small)
        assert fewest_left(new, [every, large]) == min(small, 20)
    assert fewest_left(large, []) == 20
    # All less the group are ten.
    assert fewest_left(codes(1, 0, 190), [every]) == 10


def test_a_batch_that_the_published_sums_give_leaves_no_few() -> None:
    """All matches less the first batch are the second one, which is small in each cycle."""
    rows = {cycle: [codes(cycle, 0, 45)] for cycle in (1, 2)}
    first = {cycle: codes(cycle, 0, 40) for cycle in (1, 2)}
    second = {cycle: codes(cycle, 40, 5) for cycle in (1, 2)}
    assert leaves_a_few(first, rows, [])
    assert not leaves_a_few(second, rows, [first])


@pytest.mark.parametrize(
    ("module", "limit"), [(few_batches, "_MOST_CHOICES"), (few_sums, "_MOST_STEPS")]
)
def test_a_search_that_gets_too_long_answers_yes(
    module: ModuleType, limit: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The new batch has two small cells, of 15 and of 12, and no sum takes one of them away."""
    rows = {1: [codes(1, 0, 60) | codes(1, 100, 9 * number) for number in range(4)]}
    new = {1: codes(1, 0, 15) | codes(1, 200, 12)}
    assert not leaves_a_few(new, rows, [])
    monkeypatch.setattr(module, limit, 0)
    assert leaves_a_few(new, rows, [])


def test_whether_a_row_is_a_sum_of_others() -> None:
    every, group, rest = codes(1, 0, 50), codes(1, 0, 30), codes(1, 30, 20)
    assert is_a_sum(rest, [every, group])
    assert is_a_sum({match: 3 for match in rest}, [every, group])
    assert is_a_sum({}, [])
    assert not is_a_sum(rest, [every])
    assert not is_a_sum(rest, [])
    assert not is_a_sum(codes(1, 30, 19), [every, group])
