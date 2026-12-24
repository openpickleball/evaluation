# SPDX-License-Identifier: AGPL-3.0-or-later
from dataclasses import fields

import pytest

from open_evaluation.quartiles import MIN_MEMBERS, Quartiles, quartiles


def test_the_quartiles_are_interpolated_between_the_values_around_them() -> None:
    # Of 20 ordered values the quartiles are at positions 4.75, 9.5 and 14.25, from 0.
    assert quartiles([float(value) for value in range(20)]) == Quartiles(20, 4.75, 9.5, 14.25)


def test_the_order_of_the_values_does_not_matter() -> None:
    values = [float(value * 7 % 23) for value in range(23)]
    assert quartiles(values) == Quartiles(23, 5.5, 11, 16.5)


def test_fewer_than_20_values_give_nothing() -> None:
    assert MIN_MEMBERS == 20
    assert quartiles([1.0] * 19) is None
    assert quartiles([]) is None


def test_people_are_counted_and_not_their_values() -> None:
    values = [float(value) for value in range(41)]
    assert quartiles(values, members=19) is None
    assert quartiles(values, members=20) == Quartiles(20, 10, 20, 30)


def test_there_cannot_be_more_people_than_values() -> None:
    with pytest.raises(ValueError, match="more members than values"):
        quartiles([1.0] * 5, members=20)


def test_no_extreme_and_no_other_percentile_is_kept() -> None:
    assert [field.name for field in fields(Quartiles)] == ["members", "q1", "median", "q3"]
