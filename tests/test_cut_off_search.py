# SPDX-License-Identifier: AGPL-3.0-or-later
"""A search over batches that gets too long never ends in the answer that a batch is safe."""

import random

import pytest

from open_evaluation import few_sums
from open_evaluation.few_batches import leaves_a_few
from test_few_batches import one_search, random_case

# With these the first few steps say something else than all of them.
SEEDS = (124, 1399, 1585, 1771, 2073, 2216, 3468, 3575, 8013, 10300, 14289, 22886)


@pytest.mark.parametrize("limit", [0, 1, 2, 3, 5, 12])
def test_a_cut_off_search_is_never_surer_than_an_exact_one(
    limit: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    cases = [random_case(random.Random(seed)) for seed in (*SEEDS, *range(300))]
    # One search over everything, with all the steps that it needs.
    leaking = [case for case in cases if one_search(*case)]
    assert len(leaking) >= 100
    monkeypatch.setattr(few_sums, "_MOST_STEPS", limit)
    missed = [number for number, case in enumerate(leaking) if not leaves_a_few(*case)]
    assert missed == []
