# SPDX-License-Identifier: AGPL-3.0-or-later
"""The place for the parts of a candidate's report. The builders here are invented."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from no_parts import take_parts_out, without_parts
from open_evaluation.candidate_sections import (
    BUILDERS,
    DESCRIPTIONS,
    Section,
    SectionError,
    build_sections,
    missing,
)
from open_evaluation.criteria import CapResult
from open_evaluation.cycle_data import CycleData
from open_evaluation.cycle_plan import Rule
from score_data import cycle_of, small_ledger

CANDIDATE_PARTS = ("rating_shifts", "segments")
ALL_PARTS = (*CANDIDATE_PARTS, "change_caps")

type Register = Callable[..., list[CycleData]]


@pytest.fixture
def register(monkeypatch: pytest.MonkeyPatch) -> Register:
    """Put an invented builder in place. Returns the data that it was given."""
    take_parts_out(monkeypatch)

    def put(part: str, caps: CapResult | None = None) -> list[CycleData]:
        given: list[CycleData] = []

        def build(data: CycleData) -> Section:
            given.append(data)
            return Section(part, "Text.", {f"{part}.csv": "a\n1\n"}, {"movers.csv": b"x"}, caps)

        monkeypatch.setitem(BUILDERS, part, build)
        return given

    return put


@pytest.fixture(scope="module")
def data() -> CycleData:
    return cycle_of(small_ledger())


def with_rule(data: CycleData, rule: Rule) -> CycleData:
    return replace(data, plan=replace(data.plan, rule=rule))


@without_parts
def test_every_part_is_missing_without_its_builder() -> None:
    assert missing("none") == ()
    assert missing("feature") == CANDIDATE_PARTS
    assert missing("parameter-set") == ALL_PARTS


def test_every_part_can_be_built() -> None:
    assert BUILDERS.keys() == set(ALL_PARTS)
    assert missing("parameter-set") == missing("feature") == ()


def test_a_part_with_a_builder_is_not_missing(register: Register) -> None:
    register("segments")
    assert missing("feature") == ("rating_shifts",)
    assert missing("parameter-set") == ("rating_shifts", "change_caps")
    register("rating_shifts")
    assert missing("feature") == ()
    register("change_caps", "none")
    assert missing("parameter-set") == ()
    assert missing("none") == ()


def test_every_part_has_a_plain_description() -> None:
    assert tuple(DESCRIPTIONS) == ALL_PARTS
    assert DESCRIPTIONS["rating_shifts"] == "the rating-shift summary"
    assert all(text.startswith("the ") for text in DESCRIPTIONS.values())


def test_the_sections_of_the_rule_are_built_in_their_order(
    register: Register, data: CycleData
) -> None:
    # Registered in another order than the report's.
    register("change_caps", "within")
    register("segments")
    given = register("rating_shifts")
    cycle = with_rule(data, "parameter-set")
    sections = build_sections(cycle)
    assert [section.title for section in sections] == list(ALL_PARTS)
    assert [section.caps for section in sections] == [None, None, "within"]
    assert sections[0].files == {"rating_shifts.csv": "a\n1\n"}
    assert given == [cycle]


def test_a_rule_builds_only_its_own_sections(register: Register, data: CycleData) -> None:
    caps = register("change_caps", "within")
    register("segments")
    register("rating_shifts")
    titles = [section.title for section in build_sections(with_rule(data, "feature"))]
    assert titles == list(CANDIDATE_PARTS)
    assert build_sections(data) == ()
    assert caps == []


def test_a_missing_part_leaves_the_others(register: Register, data: CycleData) -> None:
    assert build_sections(with_rule(data, "feature")) == ()
    register("segments")
    [section] = build_sections(with_rule(data, "parameter-set"))
    assert section.title == "segments"


def test_the_change_caps_must_give_their_result(register: Register, data: CycleData) -> None:
    register("change_caps")
    with pytest.raises(SectionError, match="the check of the change caps gave no result"):
        build_sections(with_rule(data, "parameter-set"))


@pytest.mark.parametrize("part", CANDIDATE_PARTS)
def test_no_other_part_can_give_a_result_of_the_caps(
    part: str, register: Register, data: CycleData
) -> None:
    register(part, "within")
    with pytest.raises(SectionError, match="only the check of the change caps"):
        build_sections(with_rule(data, "parameter-set"))
