# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether the published sums give away the values of a few matches.

A mean and its count give a sum over matches, in which each match has a factor. A reader can add
and subtract such sums with any factors of their own. What is left must never be a sum over 1
to 19 matches.

Wins are whole numbers, and there a sum says more: whether it is odd or even. If every match but
one has an even factor in it, that says who won the one.
"""

from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from typing import NamedTuple

from .cycle_data import MIN_MATCHES

# The whole-number factor of each match by its id. A match that is not there has none.
type Factors = Mapping[str, int]

# The search counts modulo this prime, so nothing is ever rounded.
_PRIME = 2_147_483_647
# A longer search answers yes. The number of steps never depends on a result or on the clock.
_MOST_STEPS = 200_000
# The place in a row that says how much of the new sum is in it.
_NEW = -1

# A sum of rows: its factor for each cell of matches, without those of zero.
type _Row = dict[int, int]


def gives_a_few(new: Factors, given: Collection[Factors], *, wins: bool = False) -> bool:
    """Whether a sum with the new row leaves 1 to 19 matches.

    The values of the matches are 0 or 1 when wins is set. Then a sum that leaves exactly one
    match modulo 2 counts too. More than one gives only whether several are odd or even.

    A sum of the given rows alone does not count, because the new row is not what gives it. The
    answer is exact, but for a search that gets too long, which answers yes.
    """
    if wins and _leaves_an_odd_one(new, given):
        return True
    rows, sizes = _by_cell(new, given)
    large = sum(size >= MIN_MATCHES for size in sizes)
    left = _without(rows, large, len(sizes))
    if left is None:
        return False
    return _search(left, sizes)


def is_a_sum(new: Factors, given: Collection[Factors]) -> bool:
    """Whether the new row is a sum of the given ones, with any factors. It needs no search."""
    rows, sizes = _by_cell(new, given)
    for place in range(len(sizes)):
        rows, pivot = _take_out(rows, place)
        if pivot is not None and _NEW in pivot:
            return False
    return True


def _by_cell(new: Factors, given: Collection[Factors]) -> tuple[list[_Row], list[int]]:
    """The new row and the given ones over the cells, and the size of each cell, largest first."""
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
    return rows, [sizes[cell] for cell in cells]


def _leaves_an_odd_one(new: Factors, given: Collection[Factors]) -> bool:
    """Whether a sum with the new row has an odd factor for one match alone.

    A row is a number with one bit for each match, and adding modulo 2 is an exclusive or.
    """
    bit_of: dict[str, int] = {}

    def odd(row: Factors) -> int:
        return sum(
            1 << bit_of.setdefault(match, len(bit_of))
            for match, factor in row.items()
            if factor % 2
        )

    basis: list[tuple[int, int]] = []

    def rest(bits: int) -> int:
        """What the given rows leave of it, which is the same for all that differ by them."""
        for lowest, row in basis:
            if bits & lowest:
                bits ^= row
        return bits

    # Each row of the basis has its lowest bit alone, so one pass takes all of them out.
    for one in map(odd, given):
        if left := rest(one):
            lowest = left & -left
            basis = [(low, row ^ left if row & lowest else row) for low, row in basis]
            basis.append((lowest, left))
    left = rest(odd(new))
    return left > 0 and any(rest(1 << place) == left for place in range(len(bit_of)))


def _without(rows: list[_Row], large: int, places: int) -> list[_Row] | None:
    """Independent rows for every sum that has none of the large cells, which come first.

    None when no such sum has the new row, or when the new row is a sum of the given ones.
    """
    kept = []
    for place in range(places):
        rows, pivot = _take_out(rows, place)
        if pivot is None:
            continue
        if place >= large:
            kept.append(pivot)
        elif _NEW in pivot:
            return None
    # Every cell is gone from these, so what is left of the new row in them is nothing.
    return None if any(rows) else kept


def _take_out(rows: list[_Row], place: int) -> tuple[list[_Row], _Row | None]:
    """The rows for every sum without this cell, and the row that was used to take it out.

    One row at most has the new one in it. It is used only when no other row has the cell, and
    then no sum with the new row is left.
    """
    having = [row for row in rows if place in row]
    if not having:
        return rows, None
    pivot = min(having, key=lambda row: (_NEW in row, len(row)))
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


class _Group(NamedTuple):
    """Cells that every sum of the rows has or lacks together, and their matches.

    rival is the same for the groups of which a sum with the new row can lack only one.
    """

    places: Sequence[int]
    size: int
    rival: tuple[tuple[int, int], ...]


def _search(rows: list[_Row], sizes: Sequence[int]) -> bool:
    """Whether some sum of these rows that has the new one leaves few enough matches.

    Each step takes the largest group of cells that is still open. Either the sum has none of
    it, or it has all of it, and then the group is chosen.
    """
    waiting: list[tuple[list[_Row], frozenset[int]]] = [(rows, frozenset())]
    for _ in range(_MOST_STEPS):
        if not waiting:
            return False
        rows, chosen = waiting.pop()
        if not any(_NEW in row for row in rows):
            continue
        groups = _groups(rows, sizes)
        # A chosen cell that no row has any more cannot be in a sum.
        if not chosen <= {place for group in groups for place in group.places}:
            continue
        still = [group for group in groups if chosen.isdisjoint(group.places)]
        total = sum([group.size for group in groups])
        if total - _most_lacked(still) >= MIN_MATCHES:
            continue
        if total < MIN_MATCHES:
            return True
        largest = max(still, key=lambda group: (group.size, -group.places[0]))
        used = total - sum([group.size for group in still])
        if used + largest.size < MIN_MATCHES:
            waiting.append((rows, chosen | {largest.places[0]}))
        waiting.append((_take_out(rows, largest.places[0])[0], chosen))
    return True


def _most_lacked(still: Collection[_Group]) -> int:
    """So many matches at most does a sum with the new row and the chosen groups lack.

    Among rivals it can lack one group at most, and at best that is the largest open one.
    """
    lacked: dict[tuple[tuple[int, int], ...], int] = {}
    for group in still:
        # Without any factor in the given rows, a group is in every sum with the new one.
        if group.rival:
            lacked[group.rival] = max(lacked.get(group.rival, 0), group.size)
    return sum(lacked.values())


def _groups(rows: Sequence[_Row], sizes: Sequence[int]) -> list[_Group]:
    """The groups of cells whose factors in the rows are the same but for one factor.

    Rivals have that in the given rows alone. The new row then sets them apart, whatever sum of
    the others is added to it, so it can cancel in one of them only.
    """
    columns: defaultdict[int, list[tuple[int, int]]] = defaultdict(list)
    inverse_of: dict[int, int] = {}
    new = next(row for row in rows if _NEW in row)
    for number, row in enumerate(rows):
        if row is not new:
            for place, factor in row.items():
                columns[place].append((number, factor))
    places: defaultdict[tuple[tuple[tuple[int, int], ...], int], list[int]] = defaultdict(list)
    for place, column in columns.items():
        own = new.get(place, 0)
        if (first := column[0][1]) != 1:
            inverse = inverse_of.get(first)
            if inverse is None:
                inverse = inverse_of[first] = pow(first, -1, _PRIME)
            column = [(number, factor * inverse % _PRIME) for number, factor in column]
            own = own * inverse % _PRIME
        places[tuple(column), own].append(place)
    # Every sum with the new row has these alike.
    if alone := [place for place in new if place != _NEW and place not in columns]:
        places[(), 1] = alone
    return [
        _Group(found, sum([sizes[place] for place in found]), rival)
        for (rival, _), found in places.items()
    ]
