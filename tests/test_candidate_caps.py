# SPDX-License-Identifier: AGPL-3.0-or-later
"""The check of the change caps for each kind of candidate, on the data of a cycle."""

import re
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from open_engine import Config

from new_settings import candidate_with, same_ratings, settings_of, wheel_with
from no_parts import take_parts_out
from open_evaluation import engine_caps
from open_evaluation.candidate import (
    IN_REPOSITORY,
    CandidateError,
    InRepository,
    engine_settings,
)
from open_evaluation.candidate_caps import build_change_caps
from open_evaluation.candidate_sections import BUILDERS, Section, SectionError, build_sections
from open_evaluation.change_caps import CapMove
from open_evaluation.cycle_data import CycleData, build_cycle_data
from open_evaluation.cycle_plan import (
    ApprovedMove,
    Candidate,
    InRepositoryCandidate,
    ParametersCandidate,
)
from open_evaluation.engine_caps import NEW_SETTING, NO_MOVE, Cap, EngineCapsError
from score_data import CFG, LOCK, RELEASE, STOP, plan_with, records_of, small_ledger
from test_candidate import changed_fingerprint, engine_candidate, make_wheel

FIFTH = "20% of the current value"
ENGINE_1_1_0 = "This check uses the change caps of engine 1.1.0, the release in the lock."


def with_parameters(**changes: Any) -> ParametersCandidate:
    return ParametersCandidate("parameters", "v1", changes, changed_fingerprint(changes), RELEASE)


def in_repository(**setting: Any) -> InRepositoryCandidate:
    return InRepositoryCandidate("in_repository", "test", setting, "0.1.0", "6" * 64, RELEASE)


type Register = Callable[..., None]


@pytest.fixture
def register(monkeypatch: pytest.MonkeyPatch) -> Register:
    """Put code in this package that repeats the release at these values."""

    def put(**no_change: Any) -> None:
        monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(same_ratings, no_change, True))

    return put


def cycle(candidate: Candidate, wheel: Path | None = None, **changes: Any) -> CycleData:
    given = {"plan": plan_with(candidate), "wheel": wheel, "locked_version": "1.1.0"} | changes
    ledger = records_of(small_ledger())
    return build_cycle_data(ledger, lock_date=LOCK, stop=STOP, cfg=CFG, **given)


def moves(section: Section) -> list[tuple[str, str, Any, Any]]:
    return [(one.setting, one.cap, one.old, one.new) for one in section.moves]


# The settings of a candidate.


def test_only_a_parameter_set_has_the_settings_of_its_candidate(register: Register) -> None:
    register(w=0.5)
    settings = settings_of(CFG)
    assert cycle(with_parameters(k_min=0.1)).candidate_settings == settings | {"k_min": 0.1}
    assert cycle(in_repository(w=0.4)).candidate_settings == settings | {"w": 0.4}
    feature = replace(plan_with(in_repository(w=0.4)), rule="feature")
    assert cycle(in_repository(w=0.4), plan=feature).candidate_settings is None
    none = replace(feature, rule="none", candidate=None)
    assert cycle(in_repository(w=0.4), plan=none).candidate_settings is None


def test_the_settings_of_an_engine_come_from_its_own_wheel(tmp_path: Path) -> None:
    wheel = wheel_with(tmp_path / "engine.whl", "win_weight", team_weight=0.4, a_limit=None)
    candidate = candidate_with(wheel, RELEASE, "win_weight", team_weight=0.4, a_limit=None)
    expected = settings_of(CFG) | {"team_weight": 0.4, "a_limit": None}
    del expected["win_weight"]
    assert engine_settings(candidate, wheel) == expected
    assert cycle(candidate, wheel).candidate_settings == expected
    assert "team_weight" not in Config.published("v1").to_dict()


@pytest.mark.parametrize(
    "edit", ["Config.to_dict = lambda self: [1]", "Config.to_dict = lambda self: {'a': {1}}"]
)
def test_an_engine_that_does_not_give_its_settings_is_an_error(edit: str, tmp_path: Path) -> None:
    wheel = make_wheel(tmp_path / "engine.whl", edit=f"\n{edit}\n")
    with pytest.raises(CandidateError, match="engine"):
        engine_settings(engine_candidate(wheel), wheel)


# What the check says.


def test_a_candidate_within_its_caps() -> None:
    change = {"k_min": 0.1, "win_weight": 0.1}
    found = build_change_caps(cycle(with_parameters(**change)))
    assert (found.title, found.caps, found.moves) == ("Change caps", "within", ())
    assert (found.files, found.private) == ({}, {})
    assert found.body.startswith(ENGINE_1_1_0)
    assert (
        "| Setting | Cap | Move |\n"
        "| --- | --- | --- |\n"
        f"| `k_min` | {FIFTH} | 0.1079136690647482 to 0.1 |\n"
        "| `win_weight` | 0.1 | 0.0 to 0.1 |"
    ) in found.body


def test_a_candidate_past_a_cap() -> None:
    change = {"k_min": 0.05, "k_max": 0.5, "default_rating": 3.6}
    found = build_change_caps(cycle(with_parameters(**change)))
    assert found.caps == "broken"
    assert found.moves == (
        CapMove("default_rating", NO_MOVE, 3.5, 3.6),
        CapMove("k_min", FIFTH, 0.1079136690647482, 0.05),
    )
    # The moves past a cap get their own table, with what the plan approves.
    assert "| `k_max` |" in found.body
    assert "| `k_min` |" not in found.body and "| `default_rating` |" not in found.body


@pytest.mark.parametrize("change", [{"k_min": 0.1}, {"k_min": 0.05}, {"default_rating": 3.6}])
def test_the_body_does_not_say_what_follows(change: Mapping[str, Any]) -> None:
    body = build_change_caps(cycle(with_parameters(**change))).body.lower()
    for words in ("approv", "broke", "stayed within", "passed", "ship", "criterion"):
        assert words not in body


def test_an_engine_with_a_new_setting_goes_past_the_caps(tmp_path: Path) -> None:
    new = {"team_weight": 0.4, "a_limit": None, "k_min": 0.1}
    wheel = wheel_with(tmp_path / "engine.whl", **new)
    found = build_change_caps(cycle(candidate_with(wheel, RELEASE, **new), wheel))
    assert found.caps == "broken"
    assert moves(found) == [("team_weight", NEW_SETTING, None, 0.4)]
    assert "| `k_min` |" in found.body
    # It has no value, so it is no move, and the report names it.
    assert "`a_limit`" in found.body


def test_an_engine_that_lost_a_setting_goes_past_the_caps(tmp_path: Path) -> None:
    wheel = wheel_with(tmp_path / "engine.whl", "win_weight")
    found = build_change_caps(cycle(candidate_with(wheel, RELEASE, "win_weight"), wheel))
    assert (found.caps, moves(found)) == ("broken", [("win_weight", "0.1", 0.0, None)])


def test_an_engine_with_a_new_setting_without_a_value_moves_nothing(tmp_path: Path) -> None:
    wheel = wheel_with(tmp_path / "engine.whl", a_limit=None)
    found = build_change_caps(cycle(candidate_with(wheel, RELEASE, a_limit=None), wheel))
    assert (found.caps, found.moves) == ("within", ())
    assert "moved no setting" in found.body and "`a_limit`" in found.body
    assert "| --- |" not in found.body


def test_code_in_this_repository_starts_where_it_repeats_the_release(register: Register) -> None:
    register(w=0.5, k_min=0.1)
    found = build_change_caps(cycle(in_repository(w=0.4, k_min=0.11)))
    assert (found.caps, moves(found)) == ("broken", [("w", NEW_SETTING, 0.5, 0.4)])
    # A setting with the name of an engine setting has its cap.
    assert f"| `k_min` | {FIFTH} | 0.1 to 0.11 |" in found.body
    found = build_change_caps(cycle(in_repository(w=0.5, k_min=0.2)))
    assert moves(found) == [("k_min", FIFTH, 0.1, 0.2)]


def test_code_in_this_repository_that_leaves_a_setting_out_or_adds_one(register: Register) -> None:
    register(w=0.5, k_min=0.1)
    found = build_change_caps(cycle(in_repository(v=1, version="2")))
    assert (found.caps, moves(found)) == (
        "broken",
        [
            ("k_min", FIFTH, 0.1, None),
            ("v", NEW_SETTING, None, 1),
            ("version", NEW_SETTING, None, "2"),
            ("w", NEW_SETTING, 0.5, None),
        ],
    )


def test_each_value_of_a_mapping_of_code_here_is_a_move(register: Register) -> None:
    register(w={"a": 0.5, "b": 0.5})
    found = build_change_caps(cycle(in_repository(w={"a": 0.4, "b": 0.5})))
    assert moves(found) == [("w[a]", NEW_SETTING, 0.5, 0.4)]


PAST = "The candidate moved these settings past a cap"
COUNTS = "which counts as a move past the caps"


def about_past(section: Section) -> str:
    [line] = [one for one in section.body.splitlines() if one.startswith(PAST)]
    return line


def test_the_body_explains_a_new_setting_of_an_engine(tmp_path: Path) -> None:
    one, two = {"team_weight": 0.4}, {"team_weight": 0.4, "new_mode": "a", "default_rating": 3.6}
    said = []
    for number, changes in enumerate((one, two)):
        wheel = wheel_with(tmp_path / f"{number}.whl", **changes)
        data = cycle(candidate_with(wheel, RELEASE, **changes), wheel)
        said.append(about_past(build_change_caps(data)))
    assert said == [
        f"{PAST}. `team_weight` is a new setting that the release does not have, {COUNTS}, and "
        "`null` as the start of `team_weight` means that there is no such setting there.",
        f"{PAST}. `new_mode` and `team_weight` are new settings that the release does not have, "
        f"{COUNTS}, and `null` as the start of `new_mode` and `team_weight` means that there is "
        "no such setting there.",
    ]


def test_the_body_explains_a_new_setting_of_code_here(register: Register) -> None:
    """It has a start of its own, so null is only there for one that the code does not name."""
    register(w={"a": 0.5, "b": 0.5})
    found = build_change_caps(cycle(in_repository(w={"a": 0.4, "b": 0.4})))
    known = f"{PAST}. `w` is a new setting that the release does not have, {COUNTS}."
    assert about_past(found) == known
    found = build_change_caps(cycle(in_repository(w={"a": 0.4, "b": 0.4}, v=1)))
    assert about_past(found) == (
        f"{PAST}. `v` and `w` are new settings that the release does not have, {COUNTS}, and "
        "`null` as the start of `v` means that there is no such setting there."
    )


def test_a_null_of_the_release_is_not_explained_as_a_new_setting() -> None:
    found = build_change_caps(cycle(with_parameters(connectivity_reliability_cap=50)))
    assert moves(found) == [("connectivity_reliability_cap", NO_MOVE, None, 50)]
    assert about_past(found) == f"{PAST}:"


# Which release's caps.


@pytest.mark.parametrize("change", [{"k_min": 0.1}, {"default_rating": 5.0}])
def test_a_locked_release_without_caps_has_none(change: Mapping[str, Any]) -> None:
    found = build_change_caps(cycle(with_parameters(**change), locked_version="1.0.0"))
    assert (found.caps, found.moves) == ("none", ())
    assert "Engine 1.0.0, the release in the lock, has no change caps." in found.body


def test_a_new_setting_has_no_cap_where_there_are_none(register: Register) -> None:
    register(w=0.5)
    found = build_change_caps(cycle(in_repository(w=0.4), locked_version="1.0.0"))
    assert (found.caps, found.moves) == ("none", ())


def test_the_caps_are_those_of_the_release_in_the_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Newer code can have the caps of a newer release, and the engine that runs is 1.1.0."""
    newer = dict(engine_caps.CAPS_BY_RELEASE) | {"1.2.0": {"k_min": Cap("absolute", 0.001)}}
    monkeypatch.setattr(engine_caps, "CAPS_BY_RELEASE", newer)
    candidate = with_parameters(k_min=0.1)
    assert build_change_caps(cycle(candidate)).caps == "within"
    found = build_change_caps(cycle(candidate, locked_version="1.2.0"))
    assert moves(found) == [("k_min", "0.001", 0.1079136690647482, 0.1)]
    assert "engine 1.2.0" in found.body


def test_a_locked_release_without_a_copy_is_an_error() -> None:
    with pytest.raises(EngineCapsError, match="engine 1.2.0"):
        build_change_caps(cycle(with_parameters(k_min=0.1), locked_version="1.2.0"))


def test_missing_data_are_an_error_and_not_a_result() -> None:
    data = cycle(with_parameters(k_min=0.1))
    for gone in ({"locked_version": None}, {"candidate_settings": None}):
        with pytest.raises(SectionError, match="change caps"):
            build_change_caps(replace(data, **gone))


# With the moves that the plan approves.


@pytest.mark.parametrize(
    ("to", "result", "words"),
    [
        (0.4, "approved", "| yes, null to 0.4 |"),
        (0.5, "broken", "| no, the plan approves only null to 0.5 |"),
    ],
)
def test_a_new_setting_of_an_engine_is_approved_at_its_value(
    to: float, result: str, words: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    take_parts_out(monkeypatch)
    monkeypatch.setitem(BUILDERS, "change_caps", build_change_caps)
    wheel = wheel_with(tmp_path / "engine.whl", team_weight=0.4)
    candidate = candidate_with(wheel, RELEASE, team_weight=0.4)
    approved = (ApprovedMove("team_weight", None, to, "Why."),)
    plan = replace(plan_with(candidate), approved_moves=approved)
    data = cycle(candidate, wheel, plan=plan)
    # A cycle this small has no test, and so no such part. The candidate's side is made larger.
    scored = tuple(data.scored) * 20
    [found] = build_sections(replace(data, scored=scored))
    assert found.caps == result
    assert words in found.body
    assert re.search(r"past a cap\. [^\n]+\n\n\| Setting \|", found.body)


@pytest.mark.parametrize(
    ("setting", "to", "result"), [(0.4, 0.4, "approved"), (0.3, 0.4, "broken")]
)
def test_an_approval_that_is_narrower_than_the_move_does_not_cover_it(
    setting: float, to: float, result: str, register: Register, monkeypatch: pytest.MonkeyPatch
) -> None:
    take_parts_out(monkeypatch)
    monkeypatch.setitem(BUILDERS, "change_caps", build_change_caps)
    register(w=0.5)
    approved = (ApprovedMove("w", 0.5, to, "Why."),)
    plan = replace(plan_with(in_repository(w=setting)), approved_moves=approved)
    data = cycle(in_repository(w=setting), plan=plan)
    [found] = build_sections(replace(data, scored=tuple(data.scored) * 20))
    assert found.caps == result
