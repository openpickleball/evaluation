# SPDX-License-Identifier: AGPL-3.0-or-later
"""The months of the window make up the scored set, and nothing else is in them."""

import pytest
from open_engine import Match

from conftest import engine_match
from open_evaluation.information import Information
from test_hidden_groups import of_table, shown_groups
from test_information import cycle_with, informed


def months_with(history: int, before_lock: int, after_lock: int, april: int) -> list[Match]:
    """January's five matches of burn-in and so many more, then March and April.

    The lock date is 11 March, day 10, and the window ends on 10 April, day 40.
    """
    counts = ((-50, history + 5), (3, before_lock), (11, after_lock), (31, april))
    return [
        engine_match(100 * place + number, day=first + number % 8)
        for place, (first, count) in enumerate(counts)
        for number in range(count)
    ]


def counts_of(found: Information) -> dict[str, int]:
    return {one.group: one.estimate.matches for one in of_table(found, "month")}


def test_the_month_of_the_lock_date_is_two_groups() -> None:
    found = informed(cycle_with(months_with(20, 21, 22, 23)))
    assert counts_of(found) == {
        "2027-01": 20,
        "2027-03, history": 21,
        "2027-03, window": 22,
        "2027-04": 23,
    }
    assert found.months == {
        "2027-01": "history",
        "2027-03, history": "history",
        "2027-03, window": "window",
        "2027-04": "window",
    }
    assert shown_groups(of_table(found, "month")) == set(found.months)


def test_the_lock_dates_month_has_the_same_name_when_one_part_is_empty() -> None:
    assert list(counts_of(informed(cycle_with(months_with(20, 0, 20, 0))))) == [
        "2027-01",
        "2027-03, window",
    ]


@pytest.mark.parametrize("before_lock", [0, 5, 30])
@pytest.mark.parametrize(("after_lock", "april"), [(3, 40), (40, 3), (25, 30), (12, 6)])
def test_the_scored_set_less_the_shown_months_is_no_small_group(
    before_lock: int, after_lock: int, april: int
) -> None:
    data = cycle_with(months_with(20, before_lock, after_lock, april))
    found = informed(data)
    counts = counts_of(found)
    window = {group for group, part in found.months.items() if part == "window"}
    assert sum(counts[group] for group in window) == len(data.scored)
    shown = shown_groups(of_table(found, "month"))
    left = len(data.scored) - sum(counts[group] for group in window & shown)
    # With no month shown, what is left is the published total itself.
    assert left == 0 or left >= 20 or not window & shown


def test_a_small_month_of_the_history_withholds_no_other() -> None:
    measures = of_table(informed(cycle_with(months_with(20, 5, 20, 21))), "month")
    assert shown_groups(measures) == {"2027-01", "2027-03, window", "2027-04"}
    assert not any(one.withheld for one in measures)


def test_a_small_month_of_the_window_withholds_only_one_of_the_window() -> None:
    measures = of_table(informed(cycle_with(months_with(20, 21, 3, 30))), "month")
    assert shown_groups(measures) == {"2027-01", "2027-03, history"}
    assert {one.group for one in measures if one.withheld} == {"2027-04"}
