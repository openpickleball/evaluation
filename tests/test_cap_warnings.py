# SPDX-License-Identifier: AGPL-3.0-or-later
"""A move past a change cap that nobody approved is said before the lock, and stops nothing."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pytest

from conftest import git
from cycle_ends import with_plan
from few_matches import make_parts
from lock_repo import Place
from new_settings import candidate_with, same_ratings, wheel_with
from open_evaluation import engine_caps
from open_evaluation.candidate import IN_REPOSITORY, InRepository
from open_evaluation.cli import main
from open_evaluation.cycle_plan import ParametersCandidate
from open_evaluation.records import Records
from open_evaluation.release import read_release
from open_evaluation.standin import generate
from test_candidate import changed_fingerprint, engine_candidate, make_wheel
from test_check_cycles import plan_files, problems
from test_lock import in_repository

__all__ = ["problems"]  # a fixture

KINDS = ("parameters", "engine", "in_repository")
REASON = "Two sources agree."
BROKE = "the report will say that the candidate broke the change caps"


@pytest.fixture(autouse=True)
def every_part(monkeypatch: pytest.MonkeyPatch) -> None:
    """Else CI refuses every plan with a candidate, and nothing here is about that."""
    make_parts(monkeypatch)
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:100])


@dataclass(frozen=True)
class Given:
    """A plan with a candidate that makes one move past a cap, and its wheel."""

    place: Place
    fields: dict[str, Any]
    wheel: Path | None
    # What a message says of the move, and an approved move that covers it.
    said: str
    approval: dict[str, Any]


type Give = Callable[..., Given]


@pytest.fixture
def give(place: Place, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Give:
    def put(kind: str) -> Given:
        release = read_release(place.repo / "release.json")
        wheel = None
        if kind == "parameters":
            changes = {"default_rating": 3.1}
            found = ParametersCandidate(
                kind, release.parameter_set, changes, changed_fingerprint(changes), release
            )
            candidate, move = asdict(found), ("default_rating", 3.0, 3.1, "no move")
        elif kind == "engine":
            wheel = wheel_with(tmp_path / "engine.whl", team_weight=0.4)
            candidate = asdict(candidate_with(wheel, release, team_weight=0.4))
            move = ("team_weight", None, 0.4, "none for a new setting")
        else:
            entry = InRepository(same_ratings, {"w": 0.5}, True)
            monkeypatch.setitem(IN_REPOSITORY, "test", entry)
            candidate, move = in_repository(place), ("w", 0.5, 0.4, "none for a new setting")
        setting, old, new, cap = move
        said = f"moves {setting} from {json.dumps(old)} to {new}, which is past the change caps"
        return Given(
            place,
            {"rule": "parameter-set", "candidate": candidate},
            wheel,
            f"{said} (cap: {cap})",
            {"setting": setting, "from": old, "to": new, "reason": REASON},
        )

    return put


@dataclass(frozen=True)
class Checked:
    code: int
    out: str
    err: str

    @property
    def warnings(self) -> list[str]:
        return [line for line in self.out.splitlines() if line.startswith("WARNING: ")]

    @property
    def notices(self) -> list[str]:
        return [line for line in self.out.splitlines() if line.startswith("NOTICE: ")]


type Check = Callable[..., Checked]


@pytest.fixture
def check(
    place: Place,
    problems: Callable[..., list[str]],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> Check:
    """Run check-cycles on a branch with these fields in the plan of cycle 1."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)

    def run(wheel: Path | None = None, **fields: Any) -> Checked:
        problems(plan_files(place, **fields))
        capsys.readouterr()
        options = [] if wheel is None else ["--candidate-wheel", str(wheel)]
        code = main(["check-cycles", "--repo", str(place.repo), "--base", "origin/main", *options])
        return Checked(code, *capsys.readouterr())

    return run


# check-cycles.


@pytest.mark.parametrize("kind", KINDS)
def test_a_move_that_nobody_approved_is_a_warning(kind: str, give: Give, check: Check) -> None:
    given = give(kind)
    found = check(given.wheel, **given.fields)
    assert (found.code, found.err) == (0, "")
    assert found.out.startswith("The cycle files are valid (1 cycle checked).\n")
    [warning] = found.warnings
    assert warning.startswith("WARNING: cycles/01/cycle.json: the candidate ")
    assert given.said in warning
    assert "no approved move covers it" in warning
    assert BROKE in warning
    assert found.notices == []


@pytest.mark.parametrize("kind", KINDS)
def test_an_approved_move_gives_no_warning(kind: str, give: Give, check: Check) -> None:
    given = give(kind)
    found = check(given.wheel, **given.fields, approved_moves=[given.approval])
    assert (found.code, found.warnings, found.notices) == (0, [], [])


def test_a_move_within_its_cap_gives_no_warning(place: Place, check: Check) -> None:
    release = read_release(place.repo / "release.json")
    changes = {"k_min": 0.23}
    candidate = asdict(
        ParametersCandidate(
            "parameters", release.parameter_set, changes, changed_fingerprint(changes), release
        )
    )
    found = check(rule="parameter-set", candidate=candidate)
    assert (found.code, found.warnings, found.notices) == (0, [], [])


def test_an_approval_that_is_narrower_than_the_move_is_a_warning(give: Give, check: Check) -> None:
    given = give("parameters")
    found = check(**given.fields, approved_moves=[given.approval | {"to": 3.05}])
    [warning] = found.warnings
    assert given.said in warning
    assert "the plan approves only 3.0 to 3.05" in warning
    assert found.code == 0


def test_each_uncovered_move_has_its_own_warning(place: Place, check: Check) -> None:
    release = read_release(place.repo / "release.json")
    changes = {"default_rating": 3.1, "k_min": 0.05, "max_rating": 9.0}
    candidate = ParametersCandidate(
        "parameters", release.parameter_set, changes, changed_fingerprint(changes), release
    )
    move = {"setting": "default_rating", "from": 3.0, "to": 3.1, "reason": REASON}
    found = check(rule="parameter-set", candidate=asdict(candidate), approved_moves=[move])
    assert [one.split(" moves ")[1].split()[0] for one in found.warnings] == ["k_min", "max_rating"]


def test_an_engine_without_its_wheel_gets_a_notice(give: Give, check: Check) -> None:
    found = check(**give("engine").fields)
    assert (found.code, found.warnings, found.err) == (0, [], "")
    [notice] = found.notices
    assert "were not compared with the change caps" in notice
    assert "--candidate-wheel" in notice
    # It must not comfort anyone.
    for words in ("within", "no move", "valid", "passed", "fine"):
        assert words not in notice.lower()


def test_github_shows_both_beside_the_pull_request(
    give: Give, check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = give("engine")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    for wheel, starts in ((engine.wheel, "::warning::WARNING: "), (None, "::warning::NOTICE: ")):
        lines = check(wheel, **engine.fields).out.splitlines()
        assert [line for line in lines if line.startswith(starts)] == lines[1:]
        assert len(lines) == 2


def test_another_wheel_is_a_problem_and_none_of_its_code_runs(
    give: Give, check: Check, tmp_path: Path
) -> None:
    given = give("engine")
    trace = tmp_path / "trace"
    leaves = f"\nopen({str(trace)!r}, 'a').write('ran')\n"
    other = wheel_with(tmp_path / "other.whl", then=leaves, team_weight=0.4)
    found = check(other, **given.fields)
    assert found.code == 1
    digest = hashlib.sha256(other.read_bytes()).hexdigest()
    assert f"cycles/01/cycle.json: {other} has the wheel sha256 {digest}, not " in found.err
    assert not trace.exists()
    # Nothing was compared, and the output does not hide that.
    assert found.warnings == []
    [notice] = found.notices
    assert "were not compared with the change caps" in notice
    # The same wheel does leave its trace once the plan names it.
    release = read_release(given.place.repo / "release.json")
    named = asdict(candidate_with(other, release, team_weight=0.4))
    assert len(check(other, rule="parameter-set", candidate=named).warnings) == 1
    assert trace.exists()


@pytest.mark.parametrize("kind", ["parameters", "in_repository", None])
def test_a_wheel_that_no_plan_waits_for_is_a_problem(
    kind: str | None, give: Give, check: Check, tmp_path: Path
) -> None:
    wheel = make_wheel(tmp_path / "some.whl")
    found = check(wheel, **({} if kind is None else give(kind).fields))
    assert found.code == 1
    assert "--candidate-wheel" in found.err


def test_the_wheel_of_a_locked_plan_or_a_stale_one_is_a_problem(
    give: Give, check: Check, capsys: pytest.CaptureFixture[str]
) -> None:
    given = give("engine")
    built_on = given.fields["candidate"]["built_on"] | {"wheel_sha256": "0" * 64}
    stale = given.fields["candidate"] | {"built_on": built_on}
    found = check(given.wheel, rule="parameter-set", candidate=stale)
    assert (found.code, found.warnings, found.notices) == (1, [], [])
    place = given.place
    git(place.repo, "switch", "-q", "main")
    with_plan(place, 1, **given.fields)
    place.lock(1, candidate_wheel=given.wheel)
    capsys.readouterr()
    args = ["check-cycles", "--repo", str(place.repo), "--base", "origin/main"]
    assert main([*args, "--candidate-wheel", str(given.wheel)]) == 1
    assert "--candidate-wheel" in capsys.readouterr().err
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "WARNING" not in out and "NOTICE" not in out


def test_a_feature_with_its_wheel_has_no_caps(place: Place, check: Check, tmp_path: Path) -> None:
    wheel = make_wheel(tmp_path / "engine.whl")
    release = read_release(place.repo / "release.json")
    fields = {
        "rule": "feature",
        "reason": "It is faster.",
        "candidate": asdict(engine_candidate(wheel, built_on=release)),
    }
    assert check(**fields).notices == []
    found = check(wheel, **fields)
    assert (found.code, found.warnings) == (0, [])
    [notice] = found.notices
    assert "no change caps apply" in notice
    other = make_wheel(tmp_path / "other.whl", edit="# changed\n")
    found = check(other, **fields)
    assert found.code == 1
    assert "wheel sha256" in found.err


def test_an_engine_whose_settings_cannot_be_read_is_a_problem(
    place: Place, check: Check, tmp_path: Path
) -> None:
    wheel = make_wheel(tmp_path / "engine.whl", edit="\nConfig.to_dict = lambda self: [1]\n")
    release = read_release(place.repo / "release.json")
    candidate = asdict(engine_candidate(wheel, built_on=release, parameter_fingerprint="0" * 16))
    found = check(wheel, rule="parameter-set", candidate=candidate)
    assert found.code == 1
    assert "something other than its settings" in found.err


def test_a_release_without_caps_gives_no_warning(
    give: Give, check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine_caps, "CAPS_BY_RELEASE", {"1.2.0": None})
    assert check(**give("parameters").fields).warnings == []


def test_a_warning_shows_no_text_in_the_form_of_a_code(
    place: Place, check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = InRepository(same_ratings, {"mode": "a", "p_7k3m_9x2q": 1}, True)
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)
    setting = {"mode": "P-7K3M-9X2Q", "p_7k3m_9x2q": 2}
    candidate = in_repository(place, setting=setting)
    found = check(rule="parameter-set", candidate=candidate)
    assert len(found.warnings) == 2
    assert "7k3m" not in f"{found.out}{found.err}".lower()


# lock.


@pytest.mark.parametrize("kind", KINDS)
def test_the_lock_says_it_before_the_push_and_locks(
    kind: str,
    give: Give,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    given = give(kind)
    with_plan(given.place, 1, **given.fields)
    capsys.readouterr()
    before: list[str] = []
    real = Records.keep_export

    def keep(self: Any, *args: Any) -> Any:
        before.append(capsys.readouterr().out)
        return real(self, *args)

    # The first thing that a lock writes, long before its push.
    monkeypatch.setattr(Records, "keep_export", keep)
    locked = given.place.lock(1, candidate_wheel=given.wheel)
    assert locked.record.rule == "parameter-set"
    [warning] = before[0].splitlines()
    assert warning.startswith("WARNING: cycles/01/cycle.json: the candidate ")
    assert given.said in warning and BROKE in warning
    assert "cannot be changed after the lock" in warning


@pytest.mark.parametrize("kind", KINDS)
def test_the_lock_says_nothing_of_an_approved_move(
    kind: str, give: Give, capsys: pytest.CaptureFixture[str]
) -> None:
    given = give(kind)
    with_plan(given.place, 1, **given.fields, approved_moves=[given.approval])
    capsys.readouterr()
    given.place.lock(1, candidate_wheel=given.wheel)
    assert "WARNING" not in capsys.readouterr().out


def test_a_lock_that_is_refused_for_its_words_does_not_warn_first(
    give: Give, capsys: pytest.CaptureFixture[str]
) -> None:
    given = give("parameters")
    with_plan(given.place, 1, **given.fields, reason="See M-ABCD-0000-0101.")
    capsys.readouterr()
    with pytest.raises(Exception, match="the reason in"):
        given.place.lock(1)
    assert "WARNING" not in capsys.readouterr().out
