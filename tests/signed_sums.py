# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a reader can work out from sums in which each match has a factor, by linear algebra.

This knows nothing of the rules in the package. set_algebra.py does the same for sums in which
every match counts alike.
"""

from collections import Counter
from collections.abc import Collection, Iterator, Sequence

from set_algebra import rank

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
