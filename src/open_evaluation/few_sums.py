# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether the published sums give away the values of a few matches.

A mean and its count give a sum over matches, in which each match has a factor. A reader can add
and subtract such sums with any factors of their own. What is left must never be a sum over 1
to 19 matches.
"""

from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence

from .cycle_data import MIN_MATCHES

# The whole-number factor of each match by its id. A match that is not there has none.
type Factors = Mapping[str, int]

# The search counts modulo this prime, so nothing is ever rounded.
_PRIME = 2_147_483_647
# A longer search answers yes. The number of steps never depends on a result or on the clock.
_MOST_STEPS = 20_000
# The place in a row that says how much of the new sum is in it.
_NEW = -1

# A sum of rows: its factor for each cell of matches, without those of zero.
type _Row = dict[int, int]


def gives_a_few(new: Factors, given: Collection[Factors]) -> bool:
    """Whether a sum with the new row leaves 1 to 19 matches.

    A sum of the given rows alone does not count, because the new row is not what gives it. The
    answer is exact, but for a search that gets too long, which answers yes.
    """
    factors: defaultdict[str, list[tuple[int, int]]] = defaultdict(list)
    for number, row in enumerate((new, *given)):
        for match, factor in row.items():
            if factor:
                factors[match].append((number, factor))
    # The matches of a cell have the same factor in every row, so no sum tells them apart.
    sizes = Counter(map(tuple, factors.values()))
    cells = sorted(sizes, key=lambda cell: (-sizes[cell], cell))
    rows: list[_Row] = [{} for _ in range(len(given) + 1)]
    for place, cell in enumerate(cells):
        for number, factor in cell:
            rows[number][place] = factor % _PRIME
    rows[0][_NEW] = 1
    heavy = {place for place, cell in enumerate(cells) if sizes[cell] >= MIN_MATCHES}
    left = _without(rows, heavy, range(len(cells)))
    if left is None:
        return False
    return _search(left, [sizes[cell] for cell in cells])


def _without(rows: list[_Row], heavy: Collection[int], order: Collection[int]) -> list[_Row] | None:
    """Independent rows for every sum that has none of the heavy cells.

    None when the new row is a sum of the given ones.
    """
    kept = []
    for place in order:
        rows, pivot = _take_out(rows, place)
        if pivot is not None and place not in heavy:
            kept.append(pivot)
    # Every cell is gone from these, so what is left of the new row in them is nothing.
    return None if any(rows) else kept


def _take_out(rows: list[_Row], place: int) -> tuple[list[_Row], _Row | None]:
    """The rows for every sum without this cell, and the row that was used to take it out."""
    having = [row for row in rows if place in row]
    if not having:
        return rows, None
    pivot = min(having, key=len)
    inverse = pow(pivot[place], -1, _PRIME)
    left = []
    for row in rows:
        if row is pivot:
            continue
        if place in row:
            factor = row[place] * inverse % _PRIME
            row = dict(row)
            for one, value in pivot.items():
                if changed := (row.get(one, 0) - factor * value) % _PRIME:
                    row[one] = changed
                else:
                    row.pop(one, None)
        left.append(row)
    return left, pivot


def _search(rows: list[_Row], sizes: Sequence[int]) -> bool:
    """Whether some sum of these rows that has the new one leaves few enough matches.

    Each step takes the largest group of cells that is still open. Either the sum has none of
    it, or it has all of it, and then these matches count.
    """
    waiting: list[tuple[list[_Row], frozenset[int]]] = [(rows, frozenset())]
    for _ in range(_MOST_STEPS):
        if not waiting:
            return False
        rows, chosen = waiting.pop()
        if not any(_NEW in row for row in rows):
            continue
        groups = _groups(rows)
        if not chosen <= {place for group in groups for place in group}:
            continue
        counted = [(sum(sizes[place] for place in group), group) for group in groups]
        used = sum(size for size, group in counted if not chosen.isdisjoint(group))
        still = [(size, group) for size, group in counted if chosen.isdisjoint(group)]
        if used >= MIN_MATCHES:
            continue
        if used + sum(size for size, _ in still) < MIN_MATCHES:
            return True
        size, group = max(still, key=lambda one: (one[0], -one[1][0]))
        if used + size < MIN_MATCHES:
            waiting.append((rows, chosen | {group[0]}))
        waiting.append((_take_out(rows, group[0])[0], chosen))
    return True


def _groups(rows: Sequence[_Row]) -> list[list[int]]:
    """The cells that every sum of the rows has or lacks together.

    Their factors in the rows are the same but for one factor.
    """
    columns: defaultdict[int, list[tuple[int, int]]] = defaultdict(list)
    for number, row in enumerate(rows):
        for place, factor in row.items():
            if place != _NEW:
                columns[place].append((number, factor))
    groups: defaultdict[tuple[tuple[int, int], ...], list[int]] = defaultdict(list)
    for place, column in columns.items():
        if (first := column[0][1]) != 1:
            inverse = pow(first, -1, _PRIME)
            column = [(number, factor * inverse % _PRIME) for number, factor in column]
        groups[tuple(column)].append(place)
    return [sorted(group) for group in groups.values()]
