# SPDX-License-Identifier: AGPL-3.0-or-later
"""A mean needs one value for each match, whatever the number of dates."""

import pytest

from conftest import engine_match
from open_evaluation.rows import by_date, estimate


@pytest.mark.parametrize("private", [False, True])
@pytest.mark.parametrize("many", [-1, 1])
@pytest.mark.parametrize("dates", [1, 3, 4, 29, 30])
def test_another_number_of_values_is_refused(dates: int, many: int, private: bool) -> None:
    matches = [engine_match(number, day=number) for number in range(dates)]
    values = [0.5] * (dates + many)
    for make in (estimate, by_date):
        with pytest.raises(ValueError):
            make(matches, values, 20, private=private)
