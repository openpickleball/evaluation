# SPDX-License-Identifier: AGPL-3.0-or-later
import json
from pathlib import Path

import pytest

from conftest import git
from lock_repo import Place
from no_parts import take_parts_out
from open_evaluation.candidate import IN_REPOSITORY, InRepository
from open_evaluation.candidate_sections import BUILDERS
from open_evaluation.check_cycles import check_cycles
from open_evaluation.cli import main
from open_evaluation.cycle_plan import standard_plan
from open_evaluation.predict import predict
from test_candidate import CHANGE, changed_fingerprint
from test_lock import CYCLE_JSON, LOCK_MD, PLAN, cycle_json, in_repository
from test_release import RELEASE as CURRENT

SECOND_JSON = "cycles/02/cycle.json"


@pytest.fixture
def problems(place: Place):
    """Commit these files on a branch, and return what the check finds against main."""

    def check(files: dict[str, str | None]) -> list[str]:
        git(place.repo, "fetch", "-q", "--tags", "origin")
        git(place.repo, "switch", "-qC", "proposal", "origin/main")
        for name, text in files.items():
            path = place.repo / name
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
        git(place.repo, "add", "-A")
        git(place.repo, "commit", "-q", "--allow-empty", "-m", "Propose")
        return check_cycles(place.repo, "origin/main")

    return check


def plan_files(place: Place, **changes: object) -> dict[str, str]:
    return {PLAN: "Our plan.\n", CYCLE_JSON: cycle_json(place, **changes)}


@pytest.fixture
def locked(place: Place) -> dict[str, str]:
    """Lock cycle 1 with the standard plan, without merging it. Returns the locked files."""
    place.lock()
    return {name: git(place.repo, "show", f"cycle-01-lock:{name}") for name in
            (PLAN, CYCLE_JSON, LOCK_MD)}  # fmt: skip


def test_a_repository_without_cycles_passes(problems) -> None:
    assert problems({}) == []
    assert problems({"cycles/README.md": "About.\n"}) == []


def test_a_valid_plan_passes(place: Place, problems) -> None:
    assert problems(plan_files(place)) == []


@pytest.mark.parametrize("missing", [PLAN, CYCLE_JSON])
def test_half_a_plan_is_found(missing: str, place: Place, problems) -> None:
    files = plan_files(place)
    del files[missing]
    [problem] = problems(files)
    assert Path(missing).name in problem


@pytest.mark.parametrize(
    ("changes", "reason"),
    [({"cycle": 2}, "cycle must be 1"), ({"rule": "feature"}, "candidate"), ({"x": 1}, "fields")],
)
def test_a_plan_that_is_not_valid_is_found(
    changes: dict[str, object], reason: str, place: Place, problems
) -> None:
    [problem] = problems(plan_files(place, **changes))
    assert problem.startswith(f"{CYCLE_JSON}: ")
    assert reason in problem


def test_only_a_lock_may_write_the_standard_plan(problems) -> None:
    plan, rule = standard_plan(1, "no_plan_merged")
    [problem] = problems({PLAN: plan, CYCLE_JSON: rule})
    assert "only a lock writes the standard plan" in problem


@pytest.mark.parametrize("name", ["cycles/1/plan.md", "cycles/00/plan.md", "cycles/plan.md"])
def test_a_plan_in_another_place_is_found(name: str, problems) -> None:
    [problem] = problems({name: "Our plan.\n"})
    assert name.rpartition("/plan.md")[0] in problem or name in problem


def test_a_lock_file_without_a_lock_is_found(place: Place, problems) -> None:
    [problem] = problems(plan_files(place) | {LOCK_MD: "A lock.\n"})
    assert "cycle-01-lock" in problem


def test_the_package_must_be_the_one_that_the_plan_names(
    place: Place, problems, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(predict, {"w": 0.5}, False))
    feature = {"rule": "feature", "reason": "Why."}
    assert problems(plan_files(place, **feature, candidate=in_repository(place))) == []
    old = in_repository(place, package_sha256="0" * 64)
    [problem] = problems(plan_files(place, **feature, candidate=old))
    assert "0" * 64 in problem
    monkeypatch.delitem(IN_REPOSITORY, "test")
    [problem] = problems(plan_files(place, **feature, candidate=in_repository(place)))
    assert "no candidate named test" in problem


def test_changed_parameters_must_have_the_fingerprint_that_the_plan_names(
    place: Place, problems
) -> None:
    candidate = {
        "kind": "parameters",
        "parameter_set": CURRENT.parameter_set,
        "parameters": CHANGE,
        "parameter_fingerprint": changed_fingerprint(CHANGE),
        "built_on": json.loads((place.repo / "release.json").read_text()),
    }
    rule = {"rule": "parameter-set"}
    assert problems(plan_files(place, **rule, candidate=candidate)) == []
    wrong = candidate | {"parameter_fingerprint": "0" * 16}
    [problem] = problems(plan_files(place, **rule, candidate=wrong))
    assert "fingerprint" in problem
    # A stale plan may stay merged. The lock replaces it.
    stale = wrong | {"built_on": candidate["built_on"] | {"engine_version": "0.9.0"}}
    assert problems(plan_files(place, **rule, candidate=stale)) == []


def test_the_command_waits_for_the_parts_of_a_candidates_report(
    place: Place,
    problems,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    take_parts_out(monkeypatch)
    command = ["check-cycles", "--repo", str(place.repo), "--base", "origin/main"]
    candidate = {
        "kind": "parameters",
        "parameter_set": CURRENT.parameter_set,
        "parameters": CHANGE,
        "parameter_fingerprint": changed_fingerprint(CHANGE),
        "built_on": json.loads((place.repo / "release.json").read_text()),
    }
    files = plan_files(place, rule="parameter-set", candidate=candidate)
    assert problems(files) == []
    assert main(command) == 1
    [line] = capsys.readouterr().err.splitlines()
    assert line.startswith(f"open-eval: {CYCLE_JSON}: ")
    for part in ("rating-shift summary", "rating band", "change caps"):
        assert part in line
    # The lock fixed what it fixed.
    git(place.repo, "tag", "cycle-01-lock")
    assert main(command) == 0
    git(place.repo, "tag", "-d", "cycle-01-lock")
    with monkeypatch.context() as patch:
        for part in ("rating_shifts", "segments", "change_caps"):
            patch.setitem(BUILDERS, part, lambda data: None)
        assert main(command) == 0
        patch.delitem(BUILDERS, "segments")
        capsys.readouterr()
        assert main(command) == 1
        assert "change caps" not in capsys.readouterr().err
    # The lock replaces a stale plan, so its candidate needs no report.
    stale = candidate | {"built_on": candidate["built_on"] | {"engine_version": "0.9.0"}}
    stale_files = plan_files(place, rule="parameter-set", candidate=stale)
    assert problems(stale_files) == []
    assert main(command) == 0
    # Without a release nothing shows that a plan is stale, and every problem is still listed.
    problems(stale_files | {"release.json": "{}"})
    capsys.readouterr()
    assert main(command) == 1
    assert len(capsys.readouterr().err.splitlines()) == 2


def test_the_branch_of_a_lock_passes(locked: dict[str, str], problems) -> None:
    assert problems(locked) == []


def test_a_plan_for_a_locked_cycle_is_found(locked: dict[str, str], place: Place, problems) -> None:
    found = problems(plan_files(place))
    assert [problem.partition(":")[0] for problem in found] == [CYCLE_JSON, PLAN]
    assert all("cycle 1 is locked" in problem for problem in found)


@pytest.mark.parametrize("name", [PLAN, CYCLE_JSON, LOCK_MD])
@pytest.mark.parametrize("text", ["changed\n", None])
def test_a_change_to_a_locked_file_is_found(
    name: str, text: str | None, locked: dict[str, str], place: Place, problems
) -> None:
    place.merge(locked)
    assert any(problem.startswith(f"{name}: ") for problem in problems({name: text}))


def test_other_work_after_a_lock_passes(locked: dict[str, str], place: Place, problems) -> None:
    place.merge(locked)
    files = {
        "cycles/01/deviation-1/report.md": "A report.\n",
        "src/open_evaluation/extra.py": "# more\n",
        "cycles/02/plan.md": "Our plan.\n",
        SECOND_JSON: cycle_json(place, cycle=2),
    }
    assert problems(files) == []


def test_the_command_lists_every_problem(
    place: Place, problems, capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["check-cycles", "--repo", str(place.repo), "--base", "origin/main"]
    problems(plan_files(place))
    assert main(command) == 0
    assert capsys.readouterr().out == "The cycle files are valid (1 cycle checked).\n"
    problems({PLAN: "Our plan.\n", SECOND_JSON: "{"})
    assert main(command) == 1
    assert len(capsys.readouterr().err.splitlines()) == 3


def test_a_base_that_does_not_exist_is_an_error(place: Place) -> None:
    assert main(["check-cycles", "--repo", str(place.repo), "--base", "gone"]) == 2
