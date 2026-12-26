# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a reader can work out from sums in which each match has a factor, by linear algebra.

This knows nothing of the rules in the package. set_algebra.py does the same for sums in which
every match counts alike.
"""

import random
from collections import Counter
from collections.abc import Collection, Iterator, Sequence

import numpy as np

from set_algebra import PRIME, rank

type Row = Sequence[int]


def small_choices(sizes: Sequence[int], few: int, first: int = 0) -> Iterator[tuple[int, ...]]:
    """Every choice of positions whose sizes add up to at most few."""
    yield ()
    for place in range(first, len(sizes)):
        if sizes[place] <= few:
            for rest in small_choices(sizes, few - sizes[place], place + 1):
                yield (place, *rest)


def few_left(new: Collection[Row], given: Collection[Row] = (), few: int = 19) -> bool:
    """Whether a sum of the rows leaves 1 to few matches and the given rows alone do not give it.

    It tries every group of matches that is small enough, so it is only for small cycles.
    """
    every = [*new, *given]
    cells = Counter(column for column in zip(*every, strict=True) if any(column))
    small = [cell for cell, count in cells.items() if count <= few]

    def told(chosen: Collection[Row], first: int) -> int:
        """How many independent sums there are of the chosen cells alone."""
        rest = [cell for cell in cells if cell not in chosen]
        whole = [[cell[row] for cell in cells] for row in range(first, len(every))]
        outside = [[cell[row] for cell in rest] for row in range(first, len(every))]
        return rank(whole) - rank(outside)

    for places in small_choices([cells[cell] for cell in small], few):
        chosen = {small[place] for place in places}
        if chosen and told(chosen, 0) > told(chosen, len(new)):
            return True
    return False


def light_sum(
    new: Collection[Row], given: Collection[Row], rng: random.Random, *, tries: int, few: int = 19
) -> int | None:
    """The size of a small group that a sum of the rows leaves and the given rows do not.

    It solves the rows for randomly chosen matches, again and again, and looks at each row that
    comes out. Such a row has one of the chosen matches and none of the others, so a sum over a
    small group soon is one of them. It can miss a group, but what it finds is there. It is
    quick for many rows, for which few_left would never end.
    """
    every = [*new, *given]
    cells = Counter(column for column in zip(*every, strict=True) if any(column))
    names = list(cells)
    sizes = np.array([cells[name] for name in names])
    table = np.array(names, dtype=np.int64).reshape(len(names), len(every)).T % PRIME
    for _ in range(tries):
        # The large cells come first, because a small group has none of them.
        order = sorted(
            range(len(names)),
            key=lambda place: (sizes[place] <= few, -sizes[place] * rng.random() ** 2),
        )
        for row in _solved(table[:, order]):
            left = row != 0
            size = int(sizes[order][left].sum())
            if size <= few and not _is_sum(row, table[len(new) :, order]):
                return size
    return None


def _solved(table: np.ndarray) -> np.ndarray:
    """The rows in reduced form: each has its own first column, which no other row has."""
    table, done = table.copy(), 0
    for column in range(table.shape[1]):
        having = np.nonzero(table[done:, column])[0]
        if not len(having):
            continue
        pivot = done + int(having[0])
        table[[done, pivot]] = table[[pivot, done]]
        table[done] = table[done] * pow(int(table[done, column]), -1, PRIME) % PRIME
        factors = table[:, column].copy()
        factors[done] = 0
        table = (table - factors[:, None] * table[done] % PRIME) % PRIME
        done += 1
        if done == len(table):
            break
    return table[:done]


def _is_sum(row: np.ndarray, given: np.ndarray) -> bool:
    return len(_solved(np.vstack([given, row]))) == len(_solved(given))


def odd_ones(new: Collection[Row], given: Collection[Row]) -> set[int]:
    """The matches that a sum of all the rows has alone modulo 2, and no sum of the given ones.

    A sum has a match alone just when the solved rows have one with that match and no other.
    """
    return _alone([*new, *given]) - _alone(given)


def _alone(rows: Collection[Row]) -> set[int]:
    if not rows:
        return set()
    table = np.array([*rows], dtype=np.int64) % 2
    done = 0
    for column in range(table.shape[1]):
        having = done + np.nonzero(table[done:, column])[0]
        if not len(having):
            continue
        table[[done, having[0]]] = table[[having[0], done]]
        others = table[:, column] == 1
        others[done] = False
        table[others] ^= table[done]
        done += 1
        if done == len(table):
            break
    return {int(np.nonzero(row)[0][0]) for row in table if row.sum() == 1}
