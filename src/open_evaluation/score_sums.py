# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether the published scores of several systems give away how a few matches ended.

A squared error is a known number plus the result times a factor, and the factor is known from the
prediction alone. A reader can add and subtract the published scores, and a match drops out of
such a sum when its factors cancel: because two systems agree on it, because a call is even, or
because one set of matches is taken away from another. What is left must never be 1 to 19 matches.

It reads predictions and never who won. It tries whole factors from -2 to 2 for each score. A
reader who takes other factors is outside of it (METHOD.md, section 3).
"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import product

from .stand_outs import LIMITS, MIN_MATCHES, Side

_FACTORS = (0, 1, -1, 2, -2)
# Chances are kept as whole numbers of this fraction, so that a sum of them is never rounded.
_ONE = 1 << 128

# What the result of a match is multiplied with in a score of one system, in one or more parts
# that all have to cancel.
type Terms = Mapping[str, tuple[int, ...]]
# The factor of each system, in the order of the values.
type _Weights = tuple[int, ...]


@dataclass(frozen=True)
class Score:
    """A published mean over these matches: of one system, or of two with one taken away."""

    matches: frozenset[str]
    factors: Mapping[str, int]


def chance_terms(chances: Mapping[str, float]) -> Terms:
    """The factors of the results in a Brier score: the distance of a chance from an even call."""
    return {name: (_whole(chance) - _ONE // 2,) for name, chance in chances.items()}


def share_terms(side: Side) -> Terms:
    """The same in the squared error of the expected shares.

    The square of the share itself is there too. It goes only when as many scores are taken away
    as are added.
    """
    return {name: (_ONE, _whole(one.expected)) for name, one in side.items()}


def _whole(number: float) -> int:
    above, below = number.as_integer_ratio()
    return above * _ONE // below


class ScoreSums:
    """The sums of some new scores with those that a report has already.

    A sum of the given scores alone is not what the new ones tell, so at least one of the new has
    a factor. For each choice of theirs the given ones take the factors that leave the fewest.
    """

    def __init__(
        self, terms: Mapping[str, Terms], new: Sequence[Score], given: Iterable[Score]
    ) -> None:
        self._systems = [*terms]
        self._new = [*new]
        # The same score twice says nothing more.
        self._given = [*{(one.matches, *one.factors.items()): one for one in given}.values()]
        self._weights = [self._weights_of(one) for one in (*self._new, *self._given)]
        members: defaultdict[tuple[int, ...], list[str]] = defaultdict(list)
        for name in sorted(set().union(*(one.matches for one in (*self._new, *self._given)))):
            rows = enumerate((*self._new, *self._given))
            members[tuple(row for row, one in rows if name in one.matches)].append(name)
        # The largest first, because it most often shows at once that enough matches are left.
        self._cells = sorted(members, key=lambda rows: (-len(members[rows]), rows))
        nothing = {system: self._nothing(own) for system, own in terms.items()}
        self._terms = [
            [
                tuple(terms[system].get(name, nothing[system]) for system in self._systems)
                for name in members[rows]
            ]
            for rows in self._cells
        ]
        self._counts: dict[tuple[int, _Weights, float], int] = {}
        self._floors: dict[tuple[int, _Weights, tuple[int, ...], float], int] = {}
        self._found: dict[tuple[object, ...], int] = {}
        self._told: dict[tuple[int, ...], bool] = {}

    def leaves_a_few(self, shown: Collection[int] | None = None) -> bool:
        """Whether a sum leaves 1 to 19 matches. shown are the places of the new scores to try."""
        choices = [
            _FACTORS if shown is None or place in shown else (0,) for place in range(len(self._new))
        ]
        return any(self._tells(factors) for factors in product(*choices))

    def _weights_of(self, score: Score) -> _Weights:
        return tuple(score.factors.get(system, 0) for system in self._systems)

    @staticmethod
    def _nothing(own: Terms) -> tuple[int, ...]:
        return (0,) * len(next(iter(own.values()), (0,)))

    def _tells(self, factors: tuple[int, ...]) -> bool:
        first = next((one for one in factors if one), 0)
        if first <= 0:
            # The opposite of a sum says the same, and no factor at all is no sum.
            return first < 0 and self._tells(tuple(-one for one in factors))
        if factors not in self._told:
            start = tuple(
                self._added((0,) * len(self._systems), rows, factors) for rows in self._cells
            )
            cells = tuple(range(len(self._cells)))
            rows = tuple(range(len(self._new), len(self._weights)))
            self._told[factors] = any(
                0 < self._fewest(cells, rows, start, limit) < MIN_MATCHES for limit in LIMITS
            )
        return self._told[factors]

    def _added(
        self, weights: _Weights, rows: Collection[int], factors: Sequence[int], first: int = 0
    ) -> _Weights:
        """The weights with those of the rows from first on, each with its factor."""
        for row, factor in enumerate(factors, first):
            if factor and row in rows:
                weights = tuple(
                    one + factor * more
                    for one, more in zip(weights, self._weights[row], strict=True)
                )
        return weights

    def _fewest(
        self, cells: tuple[int, ...], rows: tuple[int, ...], at: tuple[_Weights, ...], limit: float
    ) -> int:
        """The fewest matches that stay in these cells, over the factors of these given rows.

        20 stands for any larger number.
        """
        key = (cells, rows, at, limit)
        if key not in self._found:
            self._found[key] = self._search(cells, rows, at, limit)
        return self._found[key]

    def _search(
        self, cells: tuple[int, ...], rows: tuple[int, ...], at: tuple[_Weights, ...], limit: float
    ) -> int:
        least = 0
        for cell, weights in zip(cells, at, strict=True):
            least += self._floor(cell, weights, rows, limit)
            if least >= MIN_MATCHES:
                return MIN_MATCHES
        if not rows:
            return least
        parts = self._apart(cells, rows)
        if len(parts) > 1:
            weights = dict(zip(cells, at, strict=True))
            total = 0
            for own, its in parts:
                total += self._fewest(own, its, tuple(weights[one] for one in own), limit)
                if total >= MIN_MATCHES:
                    return MIN_MATCHES
            return total
        # The row over the most cells first, so that the others fall apart.
        row = max(rows, key=lambda one: sum(one in self._cells[cell] for cell in cells))
        others = tuple(one for one in rows if one != row)
        best = MIN_MATCHES
        for factor in _FACTORS:
            moved = tuple(
                self._added(weights, self._cells[cell], (factor,), row)
                for cell, weights in zip(cells, at, strict=True)
            )
            best = min(best, self._fewest(cells, others, moved, limit))
            if best == least:
                break
        return best

    def _apart(
        self, cells: Iterable[int], rows: Iterable[int]
    ) -> list[tuple[tuple[int, ...], tuple[int, ...]]]:
        """The cells in groups that share none of these rows, each with its own rows."""
        groups: list[tuple[set[int], set[int]]] = []
        for cell in cells:
            own, its = {cell}, {row for row in rows if row in self._cells[cell]}
            rest = []
            for group in groups:
                if group[1] & its:
                    own |= group[0]
                    its |= group[1]
                else:
                    rest.append(group)
            groups = [*rest, (own, its)]
        return [(tuple(sorted(own)), tuple(sorted(its))) for own, its in groups]

    def _floor(self, cell: int, weights: _Weights, rows: tuple[int, ...], limit: float) -> int:
        """The fewest that can stay in this cell alone."""
        own = tuple(row for row in rows if row in self._cells[cell])
        key = (cell, weights, own, limit)
        if key not in self._floors:
            reached = {weights}
            for row in own:
                reached = {
                    self._added(one, (row,), (factor,), row)
                    for one in reached
                    for factor in _FACTORS
                }
            least = MIN_MATCHES
            for one in reached:
                least = min(least, self._count(cell, one, limit))
                if not least:
                    break
            self._floors[key] = least
        return self._floors[key]

    def _count(self, cell: int, weights: _Weights, limit: float) -> int:
        """How many matches of a cell stay in a sum with these weights, but never above 20."""
        if not any(weights):
            return 0
        key = (cell, weights, limit)
        if key not in self._counts:
            used = [(place, one) for place, one in enumerate(weights) if one]
            # Each two systems that cancel can be as far apart as the limit.
            most = _whole(limit) * max(1, (sum(abs(one) for _, one in used) + 1) // 2)
            left = 0
            for terms in self._terms[cell]:
                sums = zip(
                    *([one * part for part in terms[place]] for place, one in used), strict=True
                )
                left += any(abs(sum(parts)) > most for parts in sums)
                if left == MIN_MATCHES:
                    break
            self._counts[key] = left
        return self._counts[key]
