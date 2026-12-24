# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a reader can work out from the sums over some sets of matches, by linear algebra.

This knows nothing of the rules in the package. A mean and its count give the sum over a
set, and a reader can add and subtract such sums with any factors.
"""

from collections import Counter
from collections.abc import Collection, Iterator

PRIME = 2_147_483_647  # ranks are taken modulo this, so there is no rounding

type Sets = Collection[frozenset[str]]


def rank(rows: list[list[int]]) -> int:
    found = 0
    while rows := [row for row in rows if any(row)]:
        pivot, *rows = rows
        column = next(place for place, value in enumerate(pivot) if value)
        factor = pow(pivot[column], -1, PRIME)
        rows = [
            [(a - row[column] * factor * b) % PRIME for a, b in zip(row, pivot, strict=True)]
            for row in rows
        ]
        found += 1
    return found


def _choices(sizes: list[int], limit: int, first: int = 0) -> Iterator[tuple[int, ...]]:
    """Every choice of positions whose sizes add up to at most the limit."""
    yield ()
    for place in range(first, len(sizes)):
        if sizes[place] <= limit:
            for rest in _choices(sizes, limit - sizes[place], place + 1):
                yield (place, *rest)


def few_apart(sets: Sets, given: Sets = (), few: int = 19) -> int | None:
    """The size of a group of at most few matches of which the sums tell something.

    With given sets, only what those do not tell already. None when there is no such group.
    """
    every = [*sets, *given]
    parts = Counter(
        tuple(int(match in one) for one in every) for match in frozenset().union(*every)
    )
    # The columns are the parts that no set divides, and the rows are the sets.
    small = [part for part, count in parts.items() if count <= few]
    large = [part for part, count in parts.items() if count > few]

    def told(chosen: Collection[tuple[int, ...]], first: int) -> int:
        """How many independent sums there are of the chosen parts alone."""
        rest = [part for part in (*large, *small) if part not in chosen]
        whole = [[part[row] for part in parts] for row in range(first, len(every))]
        outside = [[part[row] for part in rest] for row in range(first, len(every))]
        return rank(whole) - rank(outside)

    for places in _choices([parts[part] for part in small], few):
        chosen = {small[place] for place in places}
        if chosen and told(chosen, 0) > told(chosen, len(sets)):
            return sum(parts[part] for part in chosen)
    return None
