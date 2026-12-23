# SPDX-License-Identifier: AGPL-3.0-or-later
import math
from collections.abc import Callable

import pytest

from open_evaluation.metrics import (
    Bin,
    absolute_error,
    accuracy,
    bins,
    brier,
    favourite_bias,
    kendall_tau,
    log_loss,
    mean_of,
    spearman,
    squared_error,
)


def test_brier_is_the_mean_squared_miss() -> None:
    # 0.2 and 0.3 off: (0.04 + 0.09) / 2.
    assert mean_of(brier, [0.8, 0.3], [1, 0]) == pytest.approx(0.065)


def test_log_loss() -> None:
    assert log_loss(0.8, 1) == pytest.approx(0.2231435513)
    assert log_loss(0.3, 0) == pytest.approx(0.3566749439)


def test_log_loss_clips_a_certain_miss() -> None:
    assert log_loss(1.0, 0) == pytest.approx(-math.log(0.000001))
    assert log_loss(0.0, 1) == pytest.approx(-math.log(0.000001))


def test_an_even_call_is_half_right() -> None:
    assert [accuracy(p, 1) for p in (0.7, 0.5, 0.2)] == [1.0, 0.5, 0.0]
    assert [accuracy(p, 0) for p in (0.7, 0.5, 0.2)] == [0.0, 0.5, 1.0]


def test_point_share_errors() -> None:
    # 0.1 under and 0.3 over.
    predicted, observed = [0.5, 0.7], [0.6, 0.4]
    assert mean_of(squared_error, predicted, observed) == pytest.approx(0.05)
    assert mean_of(absolute_error, predicted, observed) == pytest.approx(0.2)


def test_the_bias_is_taken_from_the_favourites_side() -> None:
    assert favourite_bias(0.6, 0.55) == pytest.approx(-0.05)
    # Team B is the favourite with 0.7 and gets 0.8.
    assert favourite_bias(0.3, 0.2) == pytest.approx(0.1)
    # An even call has team A as the favourite.
    assert favourite_bias(0.5, 0.6) == pytest.approx(0.1)


@pytest.mark.parametrize(("predicted", "observed"), [([], []), ([0.5], []), ([0.5], [1, 0])])
def test_empty_or_unequal_input_is_refused(predicted: list[float], observed: list[int]) -> None:
    with pytest.raises(ValueError):
        mean_of(brier, predicted, observed)
    with pytest.raises(ValueError):
        bins(predicted, observed)


def test_bins_leave_out_the_empty_ones_and_close_the_top() -> None:
    assert bins([0.05, 1.0, 0.07], [0, 1, 1]) == (
        Bin(0.0, pytest.approx(0.06), 0.5, 2),
        Bin(0.9, 1.0, 1.0, 1),
    )


def test_an_edge_value_goes_in_the_higher_bin() -> None:
    edges = [index / 10 for index in range(10)]
    # 0.1 + 0.2 is just above 0.3, and 0.7 * 10 is just above 7 in floating point.
    assert [one.lower for one in bins(edges, [1] * 10)] == edges
    assert [one.lower for one in bins([0.1 + 0.2, 0.7], [1, 1])] == [0.3, 0.7]
    assert [one.lower for one in bins([math.nextafter(0.3, 0), 0.6], [1, 1])] == [0.2, 0.6]


@pytest.mark.parametrize("outside", [-0.1, 1.1, math.nan])
def test_a_value_outside_0_to_1_has_no_bin(outside: float) -> None:
    with pytest.raises(ValueError):
        bins([0.5, outside], [1, 0])


def test_spearman_by_hand() -> None:
    # One swapped pair of four: 1 - 6 * 2 / (4 * 15).
    assert spearman([1, 2, 3, 4], [10, 30, 20, 400]) == pytest.approx(0.8)
    assert spearman([1, 2, 3], [9, 5, 1]) == -1
    # A tie takes the mean rank: 1.5, 1.5, 3 against 1, 2, 3.
    assert spearman([7, 7, 8], [1, 2, 3]) == pytest.approx(math.sqrt(3) / 2)


def test_kendall_by_hand() -> None:
    # One pair of six is the wrong way round.
    assert kendall_tau([1, 2, 3, 4], [10, 30, 20, 400]) == pytest.approx(4 / 6)
    assert kendall_tau([1, 2, 3], [9, 5, 1]) == -1
    # tau-b with one tied pair of three: 2 / sqrt(2 * 3).
    assert kendall_tau([7, 7, 8], [1, 2, 3]) == pytest.approx(2 / math.sqrt(6))


@pytest.mark.parametrize("correlation", [spearman, kendall_tau])
@pytest.mark.parametrize(("x", "y"), [([1, 1], [1, 2]), ([1, 2], [1, 1]), ([1, 2], [1, 2, 3])])
def test_a_correlation_needs_pairs_that_differ(
    correlation: Callable[[list[float], list[float]], float], x: list[float], y: list[float]
) -> None:
    with pytest.raises(ValueError):
        correlation(x, y)
