# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings with lists of mappings, or with keys of more than one kind. No release has them."""

from typing import Any

import pytest

from open_evaluation.change_caps import CapMove
from open_evaluation.engine_caps import NEW_SETTING, compare


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ([{"a": 1}], [{"a": True}]),
        ([{"a": True}], [{"a": 1}]),
        ([[{"a": [0]}]], [[{"a": [False]}]]),
        ({"b": [{"a": 1}]}, {"b": [{"a": True}]}),
        ([{"a": 1}], [{"a": 1}, {"a": 1}]),
        ([{"a": 1}], [{"b": 1}]),
        ([{"a": 1}], [[1]]),
    ],
)
def test_a_change_inside_a_list_is_a_move(old: Any, new: Any) -> None:
    assert len(compare({}, {"x": old}, {"x": new}).past) == 1


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ([{"a": 1}], [{"a": 1.0}]),
        ([{"a": 1}], ({"a": 1},)),
        ([{"a": [True, None]}], [{"a": (True, None)}]),
        ({"b": [{"a": 1}]}, {"b": [{"a": 1.0}]}),
    ],
)
def test_the_same_values_inside_a_list_are_no_move(old: Any, new: Any) -> None:
    assert compare({}, {"x": old}, {"x": new}).past == ()


def test_a_mapping_can_have_keys_of_more_than_one_kind() -> None:
    """Code in this repository gives its values without a file, so a key need not be a text."""
    found = compare({}, {"x": {"b": 1, 11: 1, None: 1}}, {"x": {"b": 2, 11: 2, None: 1}})
    assert found.past == (CapMove("x[11]", NEW_SETTING, 1, 2), CapMove("x[b]", NEW_SETTING, 1, 2))
