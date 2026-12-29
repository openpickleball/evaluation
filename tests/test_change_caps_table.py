# SPDX-License-Identifier: AGPL-3.0-or-later
"""The public table of the moves of a candidate, next to the check of the change caps."""

import csv
import io
from pathlib import Path
from typing import Any

import pytest

from cycle_ends import with_plan
from lock_repo import TERM, Place
from new_settings import candidate_with, wheel_with
from no_parts import take_parts_out
from open_evaluation.candidate import without_labels
from open_evaluation.candidate_caps import build_change_caps, public_texts
from open_evaluation.candidate_sections import (
    BUILDERS,
    CHANGE_CAPS,
    Section,
    SectionError,
    build_sections,
)
from open_evaluation.change_caps import CapMove
from open_evaluation.cycle_data import CycleData
from open_evaluation.cycle_plan import ApprovedMove
from open_evaluation.standin import generate
from open_evaluation.terms import ForbiddenTermError
from score_data import CFG, RELEASE
from test_candidate_caps import FIFTH, Register, cycle, in_repository, register, with_parameters
from test_lock import in_repository as code_of_the_plan
from test_names_of_settings import check_refused

__all__ = ["register"]  # a fixture

K_MIN = "0.24604316546762586"
type Row = tuple[str, ...]


@pytest.fixture(autouse=True)
def untested_too(monkeypatch: pytest.MonkeyPatch) -> None:
    """The cycles here are small, and the check is only made for a candidate that was tested."""
    take_parts_out(monkeypatch)
    monkeypatch.setitem(BUILDERS, CHANGE_CAPS, build_change_caps)
    monkeypatch.setattr(CycleData, "untested", False)


def table_of(data: CycleData) -> list[Row]:
    [section] = build_sections(data)
    assert list(section.files) == ["change-caps.csv"]
    header, *rows = csv.reader(io.StringIO(section.files["change-caps.csv"]))
    assert header == ["setting", "cap", "from", "to", "within_cap"]
    return [tuple(row) for row in rows]


def test_every_move_is_there_with_its_cap() -> None:
    change = {"k_min": 0.23, "default_rating": 3.1, "win_weight": 0.1}
    assert table_of(cycle(with_parameters(**change))) == [
        ("default_rating", "no move", "3.0", "3.1", "no"),
        ("k_min", FIFTH, K_MIN, "0.23", "yes"),
        ("win_weight", "0.1", "0.0", "0.1", "yes"),
    ]


def test_an_approval_changes_nothing_in_it() -> None:
    data = cycle(with_parameters(default_rating=3.1))
    move = ApprovedMove("default_rating", 3.0, 3.1, "Two sources agree.")
    approved = cycle(with_parameters(default_rating=3.1))
    object.__setattr__(approved.plan, "approved_moves", (move,))
    assert [one.caps for one in build_sections(data)] == ["broken"]
    assert [one.caps for one in build_sections(approved)] == ["approved"]
    assert table_of(data) == table_of(approved)


def test_a_new_setting_and_one_that_is_gone(tmp_path: Path) -> None:
    new = {"team_weight": 0.4, "a_limit": None, "mode": "fast", "steps": ["a", 1, True]}
    wheel = wheel_with(tmp_path / "engine.whl", "win_weight", **new)
    found = table_of(cycle(candidate_with(wheel, RELEASE, "win_weight", **new), wheel))
    assert found == [
        ("mode", "none for a new setting", "null", '"fast"', "no"),
        ("steps", "none for a new setting", "null", '["a", 1, true]', "no"),
        ("team_weight", "none for a new setting", "null", "0.4", "no"),
        ("win_weight", "0.1", "0.0", "null", "no"),
    ]


def test_code_in_this_repository_starts_at_its_own_value(register: Register) -> None:
    register(w=0.5)
    found = table_of(cycle(in_repository(w=0.4)))
    assert found == [("w", "none for a new setting", "0.5", "0.4", "no")]


def test_a_release_without_caps_still_has_its_moves() -> None:
    """An empty table would say that the candidate moved nothing."""
    data = cycle(with_parameters(default_rating=3.1), locked_version="1.0.0")
    assert build_change_caps(data).caps == "none"
    assert table_of(data) == [("default_rating", "no caps", "3.0", "3.1", "no caps")]


def test_a_value_that_no_file_can_hold_is_still_there(register: Register) -> None:
    register(mode="a")
    shown = table_of(cycle(in_repository(mode="b\ud800c")))[0][3]
    assert "\ud800" not in shown and shown.startswith('"b')


def test_moves_within_a_cap_belong_to_the_check_of_the_caps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    given: dict[str, Any] = {"within": (CapMove("k_min", FIFTH, 0.1, 0.11),)}
    section = Section("Segments", "A line.", {}, {}, **given)
    monkeypatch.setitem(BUILDERS, "segments", lambda data: section)
    with pytest.raises(SectionError, match="only the check of the change caps"):
        build_sections(cycle(with_parameters(k_min=0.1)))


def test_a_term_over_two_cells_of_the_table_stops_the_lock(
    place: Place, register: Register, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The report has a word between the two values, and this table has none."""
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:100])
    first, second = TERM.split()
    register(mode=first)
    candidate = code_of_the_plan(place, setting={"mode": second})
    with_plan(place, 1, rule="parameter-set", candidate=candidate)
    check_refused(place, ForbiddenTermError, first, second)


def test_the_checks_of_the_lock_read_the_values_without_escapes(register: Register) -> None:
    register(mode="a")
    plan = cycle(in_repository(mode="b\u00e9")).plan
    settings = {**without_labels(CFG.to_dict()), "mode": "b\u00e9"}
    body, table, plain = public_texts(plan, RELEASE, settings)
    assert "b\\u00e9" in table and "b\u00e9" not in table
    assert '"a" "b\u00e9"' in plain
