# SPDX-License-Identifier: AGPL-3.0-or-later
"""A long search goes on until it knows that no few matches are left."""

import random

from open_evaluation.few_sums import gives_a_few


def test_a_search_of_many_steps_still_finds_that_nothing_is_given_away() -> None:
    """Ninety matches in five tables, each with three groups, and a share. It needs 28,000 steps."""
    rng = random.Random(2)
    favourite = [rng.choice((1, -1)) for _ in range(90)]
    given = []
    for table in range(5):
        group_of = [rng.randrange(3) for _ in range(90)]
        given += [
            {
                f"match {n}": favourite[n] if table % 2 else 1
                for n, own in enumerate(group_of)
                if own == group
            }
            for group in range(3)
        ]
    share = {f"match {n}": rng.choice((1, -1)) for n in range(90)}
    assert not gives_a_few(share, given)
