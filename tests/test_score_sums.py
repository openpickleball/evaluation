# SPDX-License-Identifier: AGPL-3.0-or-later
"""The search for a sum of scores that leaves a few matches, against one that tries everything."""

import random
from collections import Counter
from collections.abc import Sequence
from itertools import product

import numpy as np

from open_evaluation.score_sums import Score, ScoreSums, Terms, chance_terms

SYSTEMS = ("one", "two", "three")
EVERY = range(-2, 3)


def by_trying_all(terms: dict[str, Terms], new: Sequence[Score], given: Sequence[Score]) -> bool:
    """Whether a choice for the new scores leaves 1 to 19 matches with the best of the others."""
    names = sorted(set().union(*(one.matches for one in (*new, *given))))
    rows = [
        [
            sum(factor * terms[system][name][0] for system, factor in one.factors.items())
            if name in one.matches
            else 0
            for name in names
        ]
        for one in (*new, *given)
    ]
    # The chances are eighths, so the numbers are whole and small.
    table = np.array(rows, dtype=object) // (1 << 125)
    table = table.astype(int)
    others = np.array([*product(EVERY, repeat=len(given))]) @ table[len(new) :]
    for factors in product(EVERY, repeat=len(new)):
        if any(factors):
            left = ((np.array(factors) @ table[: len(new)] + others) != 0).sum(axis=1).min()
            if 0 < left < 20:
                return True
    return False


def test_the_search_finds_what_trying_all_finds() -> None:
    rng, seen = random.Random(691), Counter()
    for _ in range(150):
        names = [str(n) for n in range(rng.choice((30, 60)))]
        # Matches of one block and system mostly have one chance, so that many sums cancel.
        likely = {(system, n): rng.randint(1, 7) / 8 for system in SYSTEMS for n in range(3)}
        blocks = {name: rng.randrange(3) for name in names}
        chances = {
            system: {
                name: likely[system, blocks[name]] if rng.random() < 0.9 else rng.randint(1, 7) / 8
                for name in names
            }
            for system in SYSTEMS
        }
        terms = {system: chance_terms(own) for system, own in chances.items()}
        sets = [frozenset(names)]
        sets += [frozenset(one for one in names if blocks[one] == n) for n in range(3)]
        sets.append(frozenset(rng.sample(names, 25)))

        def score(rng: random.Random = rng, sets: Sequence[frozenset[str]] = sets) -> Score:
            one, other = rng.sample(SYSTEMS, 2)
            factors = {one: 1, other: -1} if rng.random() < 0.4 else {one: 1}
            return Score(rng.choice(sets), factors)

        new, given = [score() for _ in range(2)], [score() for _ in range(rng.randint(0, 4))]
        found = ScoreSums(terms, new, given).leaves_a_few()
        assert found is by_trying_all(terms, new, given)
        seen[found] += 1
    assert min(seen[True], seen[False]) >= 20, seen


def test_only_the_shown_scores_are_tried() -> None:
    names = [str(n) for n in range(40)]
    few, all_of = frozenset(names[:5]), frozenset(names)
    terms = {"one": chance_terms({name: 0.7 for name in names})}
    sums = ScoreSums(terms, [Score(few, {"one": 1}), Score(all_of, {"one": 1})], [])
    assert sums.leaves_a_few()
    assert sums.leaves_a_few([0])
    assert not sums.leaves_a_few([1])
    assert not sums.leaves_a_few([])


def test_a_sum_of_the_given_scores_alone_does_not_count() -> None:
    names = [str(n) for n in range(60)]
    terms = {"one": chance_terms({name: 0.7 for name in names})}
    given = [Score(frozenset(names[:40]), {"one": 1}), Score(frozenset(names[:35]), {"one": 1})]
    assert not ScoreSums(terms, [Score(frozenset(names[40:]), {"one": 1})], given).leaves_a_few()
