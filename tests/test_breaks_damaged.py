# SPDX-License-Identifier: AGPL-3.0-or-later
"""A private record with a wrong number that still looks right is damaged, and is named."""

import json

import pytest

from break_places import (
    add_second_window,
    choose_breaks,
    kept,
    report_of,
    scored_at,
    totals_of,
)
from score_repo import LATER, NOW, ScorePlace


@pytest.mark.parametrize("damage", ["sum", "factor", "large factor"])
def test_a_changed_number_in_a_record_is_named(
    damage: str, scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    choose_breaks(monkeypatch, range(101, 113))
    scored_at(scoring, 1, NOW)
    path = kept(scoring)
    record = json.loads(path.read_text())
    if damage == "sum":
        record["groups"][0]["brier_sum"] += 0.5
    else:
        cell = record["cells"][-1]
        assert cell["factors"][0] == 1
        cell["factors"][0] = 0 if damage == "factor" else 2_147_483_647
    path.write_text(json.dumps(record, indent=2) + "\n")
    add_second_window(scoring)
    second = scored_at(scoring, 2, LATER)
    assert "the private record of cycle 1 is missing or damaged" in report_of(scoring, second)
    assert totals_of(scoring, second) == []
