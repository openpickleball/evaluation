# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether a batch of matches from several cycles gives away a few of them.

few_sums.py answers that for one report. Here a sum can have the rows of many reports, and one
search over all of them takes too long. But no two cycles have a match in common, and only a batch
is of more than one cycle. So most of the work can be done in each cycle alone:

- A sum leaves at least the fewest matches in each cycle that its own rows there can leave. When
  these add up to 20, it leaves no few.
- Which of the earlier batches a sum has is tried one batch after the other. In a cycle where it
  has a part of one batch only, the factor of that batch changes nothing, and so many made-up
  matches as it leaves there can stand for the whole cycle.

Only the cycles in which a sum has parts of several batches are then left for few_sums.py. The
answer is the same as that of one search over everything.
"""

from bisect import bisect_left
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from .cycle_data import MIN_MATCHES
from .few_sums import Factors, gives_a_few, is_a_sum

# The matches of a batch in each cycle, by codes that no two cycles have in common.
type Batch = Mapping[int, Factors]

_FEW = MIN_MATCHES - 1
# A search that tries more choices of batches answers yes. It never depends on a result.
_MOST_CHOICES = 5_000


def leaves_a_few(
    new: Batch, rows: Mapping[int, Sequence[Factors]], batches: Sequence[Batch]
) -> bool:
    """Whether the sum over the new batch, with the published ones, leaves 1 to 19 matches.

    rows are the published sums of each cycle, and batches those that joined a total before. As in
    few_sums.py, a sum of the published ones alone does not count.
    """
    given = [row for own in rows.values() for row in own]
    if is_a_sum(_joint(new), [*given, *map(_joint, batches)]):
        return False
    return _Search((new, *batches), rows).leaves_a_few()


def _joint(batch: Batch) -> Factors:
    return {match: factor for own in batch.values() for match, factor in own.items()}


@dataclass
class _Search:
    """The batches by their place, of which the new one is the first."""

    batches: Sequence[Batch]
    rows: Mapping[int, Sequence[Factors]]
    fewest: dict[tuple[int, int, frozenset[int]], int] = field(default_factory=dict)

    def leaves_a_few(self) -> bool:
        """Whether a sum with the new batch leaves 19 matches or fewer. None can leave nothing."""
        waiting = [(frozenset({0}), frozenset(range(1, len(self.batches))))]
        for _ in range(_MOST_CHOICES):
            if not waiting:
                return False
            # A sum has each batch of the first set, and it can have any of the second.
            has, can = waiting.pop()
            cycles = sorted({cycle for place in has for cycle in self.batches[place]})
            if sum(self._fewest_in(cycle, has, can) for cycle in cycles) > _FEW:
                continue
            near = [place for place in can if not self.batches[place].keys().isdisjoint(cycles)]
            if not near:
                # No other batch can take away anything of what is left.
                if self._leaf(has, cycles):
                    return True
                continue
            place = min(near)
            waiting += [(has | {place}, can - {place}), (has, can - {place})]
        return True

    def _parts(self, cycle: int, places: Iterable[int]) -> list[int]:
        return [place for place in sorted(places) if cycle in self.batches[place]]

    def _fewest_in(self, cycle: int, has: frozenset[int], can: frozenset[int]) -> int:
        """So many matches of this cycle at least does a sum leave that has these batches."""
        parts = self._parts(cycle, has)
        every = frozenset(self._parts(cycle, has | can))
        return max(self._fewest_left(cycle, place, every - {place}) for place in parts)

    def _fewest_left(self, cycle: int, own: int, others: frozenset[int]) -> int:
        key = cycle, own, others
        if key not in self.fewest:
            given = [*self.rows[cycle], *(self.batches[place][cycle] for place in sorted(others))]
            self.fewest[key] = fewest_left(self.batches[own][cycle], given)
        return self.fewest[key]

    def _leaf(self, has: frozenset[int], cycles: Sequence[int]) -> bool:
        """Whether a sum with the new batch and any of these leaves a few matches."""
        fewest = {cycle: self._fewest_in(cycle, has, frozenset()) for cycle in cycles}
        sums: dict[int, dict[str, int]] = {place: {} for place in sorted(has)}
        given: list[Factors] = []
        for cycle in cycles:
            parts = self._parts(cycle, has)
            if len(parts) == 1:
                [place] = parts
                sums[place] |= _made_up(fewest[cycle], f"in {cycle}")
                continue
            own = [*self.rows[cycle], *(self.batches[place][cycle] for place in parts)]
            # So many are left for this cycle beside the fewest in the others.
            if self._fewest_but_none(cycle, parts) > _FEW - sum(fewest.values()) + fewest[cycle]:
                own = _all_large(own, f"in {cycle}")
            given += own[: -len(parts)]
            for place, row in zip(parts, own[-len(parts) :], strict=True):
                sums[place] |= row
        new, given = sums.pop(0), [*given, *sums.values()]
        # Only a search in one cycle that got too long can have it leave nothing here.
        return gives_a_few(new, given) or is_a_sum(new, given)

    def _fewest_but_none(self, cycle: int, parts: Sequence[int]) -> int:
        """The fewest matches of this cycle in a sum of these batches that leaves any there.

        A sum of the cycle's own rows alone does not count, because one without it leaves fewer.
        """
        fewest, others = MIN_MATCHES, frozenset()
        # Each sum has a first of these batches, and those after it with any factor. One that the
        # others give already adds no sum. A search that got too long can give 0 for any other.
        for place in reversed(parts):
            given = [*self.rows[cycle], *(self.batches[one][cycle] for one in sorted(others))]
            if is_a_sum(self.batches[place][cycle], given):
                continue
            fewest = min(fewest, self._fewest_left(cycle, place, others))
            others |= {place}
        return fewest


def _all_large(rows: Sequence[Factors], name: str) -> list[dict[str, int]]:
    """The same rows with 20 made-up matches in each cell, so that a sum has to leave none."""
    alike = {tuple(row.get(match, 0) for row in rows) for match in set().union(*rows)}
    found: list[dict[str, int]] = [{} for _ in rows]
    for place, cell in enumerate(sorted(alike)):
        own = _made_up(MIN_MATCHES, f"{name}, {place}")
        for row, factor in zip(found, cell, strict=True):
            if factor:
                row.update(dict.fromkeys(own, factor))
    return found


def fewest_left(new: Factors, given: Sequence[Factors]) -> int:
    """The fewest matches that a sum with the new row leaves, or 20 when they are more.

    Made-up matches that only the new row has are in every such sum. So with 19 - n of them
    beside it, a sum leaves 1 to 19 matches just when one leaves n or fewer without them.
    """

    def leaves(few: int) -> bool:
        return gives_a_few({**new, **_made_up(_FEW - few, "beside")}, given)

    fewest = bisect_left(range(_FEW), True, key=leaves)
    return MIN_MATCHES if fewest == _FEW and not gives_a_few(new, given) else fewest


def _made_up(many: int, name: str) -> dict[str, int]:
    """So many matches with a code that no cycle has."""
    return {f"made up {name}, {number}": 1 for number in range(many)}
