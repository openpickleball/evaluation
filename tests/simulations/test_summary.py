# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest

from open_evaluation.simulations.summary import Band, WithinSummary, band, some_band, stays_within
from open_evaluation.simulations.summary import summarize_within as within


def test_a_band_by_hand() -> None:
    # Ten steps of 1: the 10th percentile is the second value, the 90th the tenth.
    assert band([float(value) for value in range(10, -1, -1)]) == Band(5.0, 1.0, 9.0)
    assert band([1.0, 2.0]) == Band(1.5, pytest.approx(1.1), pytest.approx(1.9))
    assert band([3.0]) == Band(3.0, 3.0, 3.0)


def test_a_band_needs_values() -> None:
    with pytest.raises(ValueError):
        band([])
    assert some_band([]) is None
    assert some_band([3.0]) == Band(3.0, 3.0, 3.0)


def test_staying_within_starts_after_the_last_value_outside() -> None:
    assert stays_within([9.0, 1.0, 9.0, 1.25, 0.75], target=1.0, tolerance=0.25) == 3
    assert stays_within([1.0, 1.0], target=1.0, tolerance=0.25) == 0
    assert stays_within([1.0, 9.0], target=1.0, tolerance=0.25) is None
    assert stays_within([], target=1.0, tolerance=0.25) is None


def test_the_runs_that_never_stay_within_are_only_counted() -> None:
    runs = [([9.0, 1.0], 1.0), ([1.0, 1.0], 1.0), ([1.0, 9.0], 1.0)]
    # The first settles from match 2 and the second from match 1.
    assert within(runs, 0.5) == WithinSummary(0.5, band([1.0, 2.0]), never=1)
    assert within(runs[2:], 0.5) == WithinSummary(0.5, None, never=1)
