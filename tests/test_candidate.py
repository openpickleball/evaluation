# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import subprocess
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import open_engine
import pytest
from open_engine import Config, Match, PrequentialPrediction

from open_evaluation import candidate as candidates
from open_evaluation import standin
from open_evaluation.candidate import (
    IN_REPOSITORY,
    CandidateError,
    InRepository,
    candidate_lock,
    is_stale,
    parity_holds,
    release_lock,
)
from open_evaluation.cycle_plan import (
    EngineCandidate,
    InRepositoryCandidate,
    ParametersCandidate,
)
from open_evaluation.lock_record import EngineLock
from open_evaluation.predict import predict
from open_evaluation.release import EngineRecord, Release
from open_evaluation.source import Package
from test_release import FILES_SHA256
from test_release import RELEASE as CURRENT

ENGINE_FOLDER = Path(open_engine.__file__).parent
CFG = Config.published(CURRENT.parameter_set)
RELEASE = Release("1.0.0", "4" * 64, CURRENT.parameter_set, CFG.parameter_fingerprint())
LOCKED = EngineRecord(RELEASE, "2" * 64)
PACKAGE = Package("0.1.0", "6" * 64)
CHANGE = {"rd_shrink_per_match": 0.5, "default_rating": 3.1}
LATER_VERSION = "9.0.0"  # an invented release that comes after every real one
IN_REPO = InRepositoryCandidate("in_repository", "test", {"w": 0.4}, "0.1.0", "6" * 64, RELEASE)


def changed_fingerprint(changes: dict[str, Any]) -> str:
    return replace(CFG, params_version=None, **changes).parameter_fingerprint()


def make_wheel(
    path: Path,
    version: str = LATER_VERSION,
    edit: str = "",
    requires: Sequence[str] = (),
    init: str = "",
) -> Path:
    """A wheel with the installed engine's files, another version, and more code at the end.

    edit goes into _config.py, before the engine itself is there, and init after everything.
    """
    with zipfile.ZipFile(path, "w") as wheel:
        for file in sorted(ENGINE_FOLDER.rglob("*")):
            if file.is_file() and "__pycache__" not in file.parts:
                name = file.relative_to(ENGINE_FOLDER.parent).as_posix()
                data = file.read_bytes()
                if name == "open_engine/_config.py":
                    data += edit.encode()
                if name == "open_engine/__init__.py":
                    data += init.encode()
                wheel.writestr(name, data)
        info = f"openpickleball_engine-{version}.dist-info"
        wheel.writestr(
            f"{info}/METADATA",
            f"Metadata-Version: 2.4\nName: openpickleball-engine\nVersion: {version}\n"
            + "".join(f"Requires-Dist: {requirement}\n" for requirement in requires),
        )
    return path


def engine_candidate(wheel: Path, **changes: Any) -> EngineCandidate:
    plan = EngineCandidate(
        kind="engine",
        source=f"v{LATER_VERSION}",
        engine_version=LATER_VERSION,
        wheel_sha256=hashlib.sha256(wheel.read_bytes()).hexdigest(),
        parameter_set=RELEASE.parameter_set,
        parameters=None,
        parameter_fingerprint=RELEASE.parameter_fingerprint,
        built_on=RELEASE,
    )
    return replace(plan, **changes)


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return make_wheel(tmp_path_factory.mktemp("wheel") / "engine.whl")


def test_a_candidate_is_stale_when_it_was_built_on_another_release() -> None:
    assert not is_stale(IN_REPO, RELEASE)
    assert not is_stale(IN_REPO, replace(RELEASE, parameter_set="v2"))
    assert is_stale(IN_REPO, replace(RELEASE, wheel_sha256="0" * 64))


def test_the_locked_release_is_recorded() -> None:
    assert release_lock(LOCKED) == EngineLock(
        kind="release",
        version="1.0.0",
        wheel_sha256="4" * 64,
        package_sha256=None,
        installed_files_sha256="2" * 64,
        parameter_set=RELEASE.parameter_set,
        parameter_fingerprint=RELEASE.parameter_fingerprint,
    )


def test_an_engine_is_recorded_from_its_own_wheel(wheel: Path) -> None:
    plan = engine_candidate(wheel)
    found = candidate_lock(plan, LOCKED, PACKAGE, wheel)
    assert (found.kind, found.version, found.wheel_sha256) == (
        "engine",
        LATER_VERSION,
        plan.wheel_sha256,
    )
    # The files are the installed engine's, and METHOD.md section 4 names their digest.
    assert found.installed_files_sha256 == FILES_SHA256
    assert found.parameter_fingerprint == RELEASE.parameter_fingerprint


def test_the_fingerprint_comes_from_the_wheel_and_not_the_installed_engine(tmp_path: Path) -> None:
    edit = """
class Other:
    def parameter_fingerprint(self):
        return "ab" * 8
Config.published = lambda label: Other()
"""
    edited = make_wheel(tmp_path / "engine.whl", edit=edit)
    plan = engine_candidate(edited, parameter_fingerprint="ab" * 8)
    assert candidate_lock(plan, LOCKED, PACKAGE, edited).parameter_fingerprint == "ab" * 8
    assert (
        Config.published(RELEASE.parameter_set).parameter_fingerprint()
        == RELEASE.parameter_fingerprint
    )


def test_an_engine_can_have_changed_settings(wheel: Path) -> None:
    fingerprint = changed_fingerprint(CHANGE)
    plan = engine_candidate(wheel, parameters=CHANGE, parameter_fingerprint=fingerprint)
    assert candidate_lock(plan, LOCKED, PACKAGE, wheel).parameter_fingerprint == fingerprint


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"wheel_sha256": "0" * 64}, "wheel sha256"),
        ({"engine_version": "1.2.0"}, f"version {LATER_VERSION}, not 1.2.0"),
        ({"parameter_fingerprint": "0" * 16}, "fingerprint"),
        ({"parameter_set": "v9"}, "parameter"),
        ({"parameters": {"no_such_setting": 1}}, "parameter"),
    ],
)
def test_a_wheel_that_differs_from_its_plan_is_refused(
    change: dict[str, Any], reason: str, wheel: Path
) -> None:
    with pytest.raises(CandidateError, match=reason):
        candidate_lock(engine_candidate(wheel, **change), LOCKED, PACKAGE, wheel)


def test_an_engine_needs_its_wheel(wheel: Path) -> None:
    with pytest.raises(CandidateError, match="--candidate-wheel"):
        candidate_lock(engine_candidate(wheel), LOCKED, PACKAGE, None)


def test_a_file_that_is_no_engine_wheel_is_refused(tmp_path: Path) -> None:
    text = tmp_path / "text.whl"
    text.write_text("no zip")
    empty = tmp_path / "empty.whl"
    with zipfile.ZipFile(empty, "w") as file:
        file.writestr("other/__init__.py", "")
    for path in (text, empty):
        with pytest.raises(CandidateError, match="not a wheel of the engine"):
            candidate_lock(engine_candidate(path), LOCKED, PACKAGE, path)


@pytest.mark.parametrize("folder", ["csv/", "/", "../"])
def test_the_description_of_a_wheel_is_at_its_top(folder: str, tmp_path: Path) -> None:
    path = tmp_path / "engine.whl"
    with zipfile.ZipFile(path, "w") as file:
        file.writestr("open_engine/__init__.py", "")
        file.writestr(
            f"{folder}engine.dist-info/METADATA", "Name: openpickleball-engine\nVersion: 1.1.0\n"
        )
    with pytest.raises(CandidateError, match="not a wheel of the engine"):
        candidate_lock(engine_candidate(path), LOCKED, PACKAGE, path)


@pytest.mark.parametrize(
    "requirement",
    [
        "numpy",
        "numpy>=2; python_version < '3.13'",
        "numpy; extra == 'dev' or python_version > '3'",
        "numpy; python_version > '3' and (extra == 'dev' or python_version > '3')",
        "numpy; extra != 'dev'",
        # Without an extra, an installer reads the name of the extra as empty.
        "numpy; extra == ''",
        "numpy @ https://example.org/numpy.whl",
    ],
)
def test_an_engine_that_needs_another_package_is_refused(requirement: str, tmp_path: Path) -> None:
    # It would run without that package, or with whatever version this environment has.
    path = make_wheel(tmp_path / "engine.whl", requires=["pytest; extra == 'dev'", requirement])
    with pytest.raises(CandidateError, match="needs another package"):
        candidate_lock(engine_candidate(path), LOCKED, PACKAGE, path)


def test_an_engine_can_name_packages_for_an_extra(tmp_path: Path) -> None:
    requires = [
        "pytest>=8; extra == 'dev'",
        'ruff ; extra=="dev"',
        "mypy; python_version >= '3.12' and extra == 'dev'",
    ]
    path = make_wheel(tmp_path / "engine.whl", requires=requires)
    assert candidate_lock(engine_candidate(path), LOCKED, PACKAGE, path).version == LATER_VERSION


def test_changed_parameters_run_on_the_locked_engine() -> None:
    plan = ParametersCandidate(
        "parameters", RELEASE.parameter_set, CHANGE, changed_fingerprint(CHANGE), RELEASE
    )
    found = candidate_lock(plan, LOCKED, PACKAGE, None)
    expected = replace(
        release_lock(LOCKED),
        kind="parameters",
        parameter_fingerprint=changed_fingerprint(CHANGE),
    )
    assert found == expected
    with pytest.raises(CandidateError, match="fingerprint"):
        candidate_lock(replace(plan, parameter_fingerprint="0" * 16), LOCKED, PACKAGE, None)


@pytest.mark.parametrize("label", ["version", "params_version"])
def test_a_label_is_no_parameter(label: str) -> None:
    plan = ParametersCandidate(
        "parameters", RELEASE.parameter_set, {label: "v3"}, "0" * 16, RELEASE
    )
    with pytest.raises(CandidateError, match=label):
        candidate_lock(plan, LOCKED, PACKAGE, None)


type Predictor = Callable[[Sequence[Match], Config, Mapping[str, Any]], list[PrequentialPrediction]]


@pytest.fixture
def register(monkeypatch: pytest.MonkeyPatch) -> Callable[[Predictor], None]:
    """Register a predictor under the name of IN_REPO, with w = 0.5 for no change."""

    def add(predictor: Predictor) -> None:
        monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(predictor, {"w": 0.5}, False))

    return add


def same(
    ledger: Sequence[Match], cfg: Config, setting: Mapping[str, Any]
) -> list[PrequentialPrediction]:
    assert setting == {"w": 0.5}
    return predict(ledger, cfg)


def test_code_in_this_repository_has_the_package_in_place_of_a_wheel(
    register: Callable[[Predictor], None],
) -> None:
    register(same)
    found = candidate_lock(IN_REPO, LOCKED, PACKAGE, None)
    assert (found.kind, found.version, found.wheel_sha256) == ("in_repository", "0.1.0", None)
    assert found.package_sha256 == PACKAGE.sha256
    assert found.installed_files_sha256 == LOCKED.installed_files_sha256


@pytest.mark.parametrize("package", [Package("0.1.0", "7" * 64), Package("0.2.0", "6" * 64)])
def test_a_package_that_changed_since_the_plan_is_refused(
    package: Package, register: Callable[[Predictor], None]
) -> None:
    register(same)
    with pytest.raises(CandidateError, match="package"):
        candidate_lock(IN_REPO, LOCKED, package, None)


def test_a_name_that_is_not_registered_is_refused() -> None:
    with pytest.raises(CandidateError, match="test"):
        candidate_lock(IN_REPO, LOCKED, PACKAGE, None)
    with pytest.raises(CandidateError, match="test"):
        parity_holds(IN_REPO, RELEASE)


def test_parity_asks_for_the_same_numbers_on_the_stand_in(
    register: Callable[[Predictor], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    seeds = []
    some = standin.generate(1)[:300]
    monkeypatch.setattr(candidates, "generate", lambda seed: seeds.append(seed) or some)

    def nudged(*args: Any) -> list[PrequentialPrediction]:
        found = same(*args)
        return [*found[:-1], replace(found[-1], expected=found[-1].expected + 1e-15)]

    def fails(*args: Any) -> list[PrequentialPrediction]:
        raise ZeroDivisionError

    results = []
    for predictor in (same, nudged, lambda *args: same(*args)[1:], fails):
        register(predictor)
        results.append(parity_holds(IN_REPO, RELEASE))
    assert results == [True, False, False, False]
    assert seeds == [1] * 4


def test_the_registered_candidates() -> None:
    assert IN_REPOSITORY.keys() == {"team-weight"}


def test_the_wheel_runs_apart_from_this_process(
    wheel: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []
    real = subprocess.run
    monkeypatch.setattr(
        candidates.subprocess, "run", lambda args, **more: seen.append(args) or real(args, **more)
    )
    candidate_lock(engine_candidate(wheel), LOCKED, PACKAGE, wheel)
    assert len(seen) == 1
    assert "-I" in seen[0]
