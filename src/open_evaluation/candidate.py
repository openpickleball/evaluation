# SPDX-License-Identifier: AGPL-3.0-or-later
"""The candidate of a cycle, as its lock records and checks it (METHOD.md section 9)."""

import email
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

import open_engine
from open_engine import Config, Match, PrequentialPrediction, RatingFormat

from . import OpenEvalError
from .checked import by_id, checked_ratings
from .cycle_plan import (
    ApprovedMove,
    Candidate,
    CyclePlan,
    CyclePlanError,
    EngineCandidate,
    InRepositoryCandidate,
    ParametersCandidate,
    Rule,
    check_rule,
    same_value,
)
from .engine_caps import EngineCapsError, caps_of
from .lock_record import EngineLock
from .predict import Ratings, predict, rate
from .release import DISTRIBUTION, EngineRecord, Release, files_digest, same_release
from .source import Package
from .standin import generate
from .team_weight import (
    NO_CHANGE,
    check_known_engine,
    check_team_weight,
    predict_weighted,
    rate_weighted,
)

_ENGINE_FOLDER = "open_engine/"
_METADATA = re.compile(r"[^/]+\.dist-info/METADATA")
_LABELS = ("version", "params_version")  # they name a Config and change no rating
_PARITY_SEED = 1
# A Requires-Dist that no installer follows unless an extra is asked for: one or more
# simple comparisons joined with "and", and one of them names an extra.
_COMPARISON = re.compile(
    r"""[a-z_]+\s*(?:===?|!=|~=|<=?|>=?)\s*(?:'[^']*'|"[^"]*")""",
)
_NAMES_EXTRA = re.compile(r"""extra\s*==\s*(?:'[^']+'|"[^"]+")""")
# The start of every script that runs an engine from the folder in its first argument.
# It ends with the candidate's Config in cfg.
ENGINE_SCRIPT = """\
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import open_engine
from open_engine import Config
if not Path(open_engine.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve()):
    sys.exit("open_engine was not imported from the candidate's folder")
cfg = Config.published(sys.argv[2])
changes = json.loads(sys.argv[3])
if changes:
    cfg = Config.from_dict({**cfg.to_dict(), "params_version": None, **changes})
"""
# What a message calls the source of an engine's values. A release is not from a plan.
_PLAN = "the plan"
_FINGERPRINT_SCRIPT = f"{ENGINE_SCRIPT}print(cfg.parameter_fingerprint())\n"
_SETTINGS_SCRIPT = f"{ENGINE_SCRIPT}print(json.dumps(cfg.to_dict()))\n"


class CandidateError(OpenEvalError):
    """A candidate is not what its cycle.json says."""


@dataclass(frozen=True)
class InRepository:
    """A candidate built in this package.

    no_change is the setting that repeats the release. changes_parameter says
    whether its setting is a parameter value, such as a team weight, which decides
    the rule of its cycle (METHOD.md section 9).

    ratings gives the ratings from the ledger, the release's Config, the setting and the date
    on which they are read, as predict.rate does for the release. Without it no report can say
    how far the ratings move, so a cycle with this candidate has to wait.

    check_setting raises CyclePlanError for a setting that the code cannot run or that changes
    nothing. check_engine raises when the code cannot run on the installed engine. Both run
    before a plan is merged and before its lock, because no error of the code is shown there:
    parity_holds takes each one as a difference from the release.

    fitted is the name of the setting whose value has to be fitted before the lock, if there is
    one. Its plan needs a fitted_value with the same value.

    on_hold is why no plan may use the candidate for now, if that was decided. The check of a plan
    and the lock refuse it with this text. The score does not, so that a cycle that has locked can
    always be finished.
    """

    predict: Callable[[Sequence[Match], Config, Mapping[str, Any]], Sequence[PrequentialPrediction]]
    no_change: Mapping[str, Any]
    changes_parameter: bool
    ratings: Callable[[Sequence[Match], Config, Mapping[str, Any], date], Ratings] | None = None
    check_setting: Callable[[Mapping[str, Any]], None] | None = None
    check_engine: Callable[[], None] | None = None
    fitted: str | None = None
    on_hold: str | None = None


# The candidates by the name that a cycle.json gives them.
IN_REPOSITORY: dict[str, InRepository] = {
    "team-weight": InRepository(
        predict=predict_weighted,
        no_change={"w": NO_CHANGE},
        changes_parameter=True,
        ratings=rate_weighted,
        check_setting=check_team_weight,
        check_engine=check_known_engine,
        fitted="w",
        on_hold=(
            "The maintainer decided this on 2026-12-27, because its fit offered a value by mistake "
            "too often in one kind of simulated league (reports/team-weight-2026-12/"
            "team-weight.md). Only a later decision of the maintainer, in a reviewed pull request, "
            "ends the hold."
        ),
    ),
}


def is_stale(candidate: Candidate, release: Release) -> bool:
    """Whether the candidate was built on, or compared with, another release than this one."""
    return not same_release(candidate.built_on, release)


def release_lock(locked: EngineRecord) -> EngineLock:
    """The record of the locked release."""
    release = locked.release
    return EngineLock(
        kind="release",
        version=release.engine_version,
        wheel_sha256=release.wheel_sha256,
        package_sha256=None,
        installed_files_sha256=locked.installed_files_sha256,
        parameter_set=release.parameter_set,
        parameter_fingerprint=release.parameter_fingerprint,
    )


def check_candidate_rule(candidate: Candidate, rule: Rule) -> None:
    """Raise CyclePlanError when a candidate in this package has the wrong rule or setting.

    cycle.json says enough about the other kinds, so its reader checks theirs.
    """
    if isinstance(candidate, InRepositoryCandidate):
        entry = registered(candidate)
        check_rule(rule, entry.changes_parameter)
        if entry.check_setting is not None:
            entry.check_setting(candidate.setting)


def check_not_on_hold(candidate: Candidate) -> None:
    """Raise CyclePlanError for a candidate that no plan may use for now."""
    if isinstance(candidate, InRepositoryCandidate) and (why := registered(candidate).on_hold):
        raise CyclePlanError(
            f"the candidate {candidate.name} is on hold, so plan the cycle without it. {why}"
        )


def check_fitted_value(plan: CyclePlan) -> None:
    """Raise CyclePlanError unless a setting that has to be fitted has its fitted value."""
    candidate, value = plan.candidate, plan.fitted_value
    if not isinstance(candidate, InRepositoryCandidate):
        return
    entry = registered(candidate)
    name = entry.fitted
    if name is None:
        return
    if (
        value is None
        or value.name != name
        or not same_value(value.value, candidate.setting.get(name))
    ):
        raise CyclePlanError(
            f"fitted_value must have the name {name} and the value of {name} in "
            f"candidate.setting, because {candidate.name} is fitted before the lock. Fit it with "
            "open-eval fit-team-weight"
            + (". But it is on hold, so no plan may use it now" if entry.on_hold else "")
        )


def check_caps_known(rule: Rule, version: str) -> None:
    """Raise CyclePlanError when a parameter set would be judged by caps that are not known here.

    version is that of the engine in the lock, or of the one that a lock would take.
    """
    if rule != "parameter-set":
        return
    try:
        caps_of(version)
    except EngineCapsError as error:
        raise CyclePlanError(str(error)) from None


def check_approved_moves(
    moves: Iterable[ApprovedMove],
    candidate: Candidate | None,
    release: Release,
    called: str = "the locked release",
) -> None:
    """Raise CyclePlanError unless each move starts where the candidate starts from the release.

    The installed engine has to be that release, which the callers check. A setting that only an
    engine of its own has starts at null. Its wheel is not needed here, so check_new_settings
    finds a name that this engine does not have either.
    """
    if not (moves := tuple(moves)):
        return
    own = registered(candidate).no_change if isinstance(candidate, InRepositoryCandidate) else {}
    settings = start_settings(candidate, Config.published(release.parameter_set))
    for move in moves:
        name, _, key = move.setting.removesuffix("]").partition("[")
        value = settings.get(name)
        found = name in settings and name not in _LABELS
        if not (found or key or name in _LABELS) and isinstance(candidate, EngineCandidate):
            if move.old is not None:
                raise CyclePlanError(
                    f"approved_moves: {called} has no setting {name}, so from must be null"
                )
            continue
        if found and (key or isinstance(value, dict)):
            found = isinstance(value, dict) and key in value
            value = value[key] if found else None
        if not found:
            raise CyclePlanError(f"approved_moves: {called} has no single value {move.setting}")
        if not same_value(move.old, value):
            where = f"where the candidate repeats {called}" if name in own else f"in {called}"
            raise CyclePlanError(
                f"approved_moves: {move.setting} is {json.dumps(value)} {where}, "
                "and from is another value"
            )


def check_new_settings(plan: CyclePlan, release: Release, wheel: Path | None) -> None:
    """Raise unless the settings of a parameter set with an engine of its own can be read.

    The score needs them for the change caps, and nothing can be changed by then. A move from
    null of a setting that neither engine has is a typing error, so it raises CyclePlanError.
    """
    candidate = plan.candidate
    if plan.rule != "parameter-set" or not isinstance(candidate, EngineCandidate):
        return
    known = engine_settings(candidate, wheel).keys()
    known |= start_settings(candidate, Config.published(release.parameter_set)).keys()
    for move in plan.approved_moves:
        if move.old is None and move.setting not in known:
            raise CyclePlanError(
                "approved_moves: neither the locked release nor the candidate's engine has a "
                f"setting {move.setting}"
            )


def candidate_lock(
    candidate: Candidate, locked: EngineRecord, package: Package, wheel: Path | None
) -> EngineLock:
    """The record of a candidate. Raises CandidateError where it differs from its cycle.json."""
    match candidate:
        case EngineCandidate():
            return engine_lock(candidate, wheel)
        case ParametersCandidate():
            # The installed engine is the locked release, which the caller has checked.
            folder = _installed_engine()
            return replace(
                release_lock(locked),
                kind="parameters",
                parameter_set=candidate.parameter_set,
                parameter_fingerprint=_checked_fingerprint(candidate, folder),
            )
        case InRepositoryCandidate():
            _check_package(candidate, package)
            entry = registered(candidate)
            if entry.check_engine is not None:
                entry.check_engine()
            return replace(
                release_lock(locked),
                kind="in_repository",
                version=package.version,
                wheel_sha256=None,
                package_sha256=package.sha256,
            )


def _check_package(candidate: InRepositoryCandidate, package: Package) -> None:
    """Raise CandidateError unless the package is the one that the plan names."""
    if (candidate.package_version, candidate.package_sha256) != (package.version, package.sha256):
        raise CandidateError(
            f"the plan names package version {candidate.package_version} with the source sha256 "
            f"{candidate.package_sha256}, and the package is version {package.version} with "
            f"{package.sha256}"
        )


def parity_holds(candidate: InRepositoryCandidate, release: Release) -> bool:
    """Whether the candidate repeats the release exactly at its no-change setting.

    It runs on the synthetic stand-in, so it reads no outcome of any window. The ratings have to
    be the same too, when the code gives any. Predictions and ratings that a score would refuse
    do not count as the same, because nobody can change the code after the lock.
    """
    entry = registered(candidate)
    ledger = [record.match for record in generate(_PARITY_SEED)]
    cfg = Config.published(release.parameter_set)
    expected = predict(ledger, cfg)
    last = max(match.played_on for match in ledger)
    try:
        predictions = list(entry.predict(ledger, cfg, entry.no_change))
        by_id(predictions)
        if predictions != expected:
            return False
        if entry.ratings is None:
            return True
        rated = with_singles(ledger)
        found = checked_ratings(entry.ratings(rated, cfg, entry.no_change, last), rated)
        return found == rate(rated, cfg, last)
    # Whatever a candidate raises, also to exit, it did not repeat the release.
    except (Exception, SystemExit):
        return False


def with_singles(ledger: Iterable[Match]) -> list[Match]:
    """These matches, each with one of singles after it between the first players of its teams.

    The stand-in for this check has doubles only, and a report shows the ratings of both.
    """
    both = []
    for match in ledger:
        a, b = match.team_a[:1], match.team_b[:1]
        singles = replace(
            match,
            match_id=f"{match.match_id}-S",
            team_a=a,
            team_b=b,
            rating_format=RatingFormat.SINGLES,
            confirmed_by=match.confirmed_by & {*a, *b},
        )
        both += [match, singles]
    return both


def registered(candidate: InRepositoryCandidate) -> InRepository:
    """The code of the candidate. Raises CandidateError when this package has none by its name."""
    if candidate.name not in IN_REPOSITORY:
        raise CandidateError(f"this package has no candidate named {candidate.name}")
    return IN_REPOSITORY[candidate.name]


def gives_ratings(candidate: Candidate) -> bool:
    """Whether a report can say how far this candidate moves the ratings. An engine always can."""
    if not isinstance(candidate, InRepositoryCandidate):
        return True
    entry = IN_REPOSITORY.get(candidate.name)
    return entry is not None and entry.ratings is not None


def engine_lock(candidate: EngineCandidate, wheel: Path | None, where: str = _PLAN) -> EngineLock:
    """The record of the engine in a wheel. where names the file that has its values."""
    with tempfile.TemporaryDirectory() as name:
        files = unpack_engine(candidate, wheel, Path(name), where)
        fingerprint = _checked_fingerprint(candidate, Path(name), where)
    return EngineLock(
        kind="engine",
        version=candidate.engine_version,
        wheel_sha256=candidate.wheel_sha256,
        package_sha256=None,
        installed_files_sha256=files_digest(files),
        parameter_set=candidate.parameter_set,
        parameter_fingerprint=fingerprint,
    )


def without_labels(settings: Mapping[str, Any]) -> dict[str, Any]:
    """The output of Config.to_dict() without the two values that only name a Config."""
    return {name: value for name, value in settings.items() if name not in _LABELS}


def start_settings(candidate: Candidate | None, cfg: Config) -> dict[str, Any]:
    """The settings that the moves of a candidate start from. cfg is the locked release's.

    Code in this repository starts at the values where it repeats the release.
    """
    settings = without_labels(cfg.to_dict())
    if isinstance(candidate, InRepositoryCandidate):
        settings |= registered(candidate).no_change
    return settings


def engine_settings(candidate: EngineCandidate, wheel: Path | None) -> dict[str, Any]:
    """The settings of an engine candidate, as its own engine gives them, without the labels."""
    with tempfile.TemporaryDirectory() as name:
        unpack_engine(candidate, wheel, Path(name))
        printed = _run_engine(_SETTINGS_SCRIPT, candidate, Path(name), _PLAN)
    try:
        found = json.loads(printed)
    except ValueError:
        found = None
    if not isinstance(found, dict):
        raise CandidateError("the candidate's engine printed something other than its settings")
    return without_labels(found)


def unpack_engine(
    candidate: EngineCandidate, wheel: Path | None, folder: Path, where: str = _PLAN
) -> dict[str, bytes]:
    """Unpack the candidate's wheel into folder. Returns the files of its package folder.

    Raises CandidateError unless the bytes that are unpacked are the ones that where names.
    """
    if wheel is None:
        raise CandidateError("the plan's candidate is an engine, so --candidate-wheel is needed")
    data = wheel.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != candidate.wheel_sha256:
        raise CandidateError(
            f"{wheel} has the wheel sha256 {digest}, not {candidate.wheel_sha256} as in {where}"
        )
    version, files = _unpack(data, wheel, folder)
    if version != candidate.engine_version:
        raise CandidateError(
            f"{wheel} is version {version}, not {candidate.engine_version} as in {where}"
        )
    return files


def _unpack(data: bytes, wheel: Path, folder: Path) -> tuple[str, dict[str, bytes]]:
    """Unpack an engine wheel. Returns its version, and the files of its package folder."""
    refusal = CandidateError(f"{wheel} is not a wheel of the engine")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            contents = {
                info.filename: archive.read(info)
                for info in archive.infolist()
                if not info.is_dir()
            }
    except zipfile.BadZipFile:
        raise refusal from None
    described = [name for name in contents if _METADATA.fullmatch(name)]
    # Without its own open_engine, the script below would read the installed one.
    if len(described) != 1 or f"{_ENGINE_FOLDER}__init__.py" not in contents:
        raise refusal
    metadata = email.message_from_bytes(contents[described[0]])
    if metadata["Name"] != DISTRIBUTION or not metadata["Version"]:
        raise refusal
    # It runs from its folder with nothing installed beside it.
    if not all(_only_for_an_extra(str(line)) for line in metadata.get_all("Requires-Dist", [])):
        raise CandidateError(
            f"{wheel} needs another package outside an extra, and it must run alone here"
        )
    # The folder is first on the path, so any other file could replace this package's
    # code or a module of Python itself.
    allowed = (_ENGINE_FOLDER, described[0].removesuffix("METADATA"))
    if not all(name.startswith(allowed) and ".." not in name.split("/") for name in contents):
        raise CandidateError(f"{wheel} holds files outside open_engine and its .dist-info folder")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extractall(folder)
    files = {
        name.removeprefix(_ENGINE_FOLDER): content
        for name, content in contents.items()
        if name.startswith(_ENGINE_FOLDER)
    }
    return metadata["Version"], files


def check_labels(parameters: Mapping[str, Any]) -> None:
    """Raise CandidateError when the parameters hold a label, which no fingerprint shows."""
    labels = [label for label in _LABELS if label in parameters]
    if labels:
        raise CandidateError(f"candidate.parameters must not hold {', '.join(labels)}")


def _only_for_an_extra(requirement: str) -> bool:
    """Whether a Requires-Dist is only for an extra. Any marker that is not simple gives False."""
    _, _, marker = requirement.partition(";")
    parts = re.split(r"\s+and\s+", marker.strip())
    return all(_COMPARISON.fullmatch(part) for part in parts) and any(
        _NAMES_EXTRA.fullmatch(part) for part in parts
    )


def refreshed_fingerprint(candidate: ParametersCandidate) -> str:
    """The fingerprint that the candidate's values have in the installed engine."""
    return _fingerprint(candidate, _installed_engine())


def _installed_engine() -> Path:
    return Path(open_engine.__file__).parent.parent


def _checked_fingerprint(
    candidate: EngineCandidate | ParametersCandidate, folder: Path, where: str = _PLAN
) -> str:
    """The fingerprint of the candidate's settings, once it is the one that where names."""
    found = _fingerprint(candidate, folder, where)
    if found != candidate.parameter_fingerprint:
        raise CandidateError(
            f"the parameters of {where} have the fingerprint {found}, "
            f"not {candidate.parameter_fingerprint}"
        )
    return found


def _fingerprint(
    candidate: EngineCandidate | ParametersCandidate, folder: Path, where: str = _PLAN
) -> str:
    """The fingerprint of the candidate's settings, from the engine in folder."""
    return _run_engine(_FINGERPRINT_SCRIPT, candidate, folder, where)


def _run_engine(
    script: str, candidate: EngineCandidate | ParametersCandidate, folder: Path, where: str
) -> str:
    """What the script prints on the candidate's settings, with the engine in folder.

    It runs in a process of its own, so that two engines never mix in this one.
    """
    changes = candidate.parameters or {}
    check_labels(changes)
    # -I keeps the current folder and the environment out, and -B writes nothing.
    command = [sys.executable, "-I", "-B", "-c", script]
    arguments = [str(folder), candidate.parameter_set, json.dumps(changes)]
    result = subprocess.run([*command, *arguments], capture_output=True, text=True)
    if result.returncode != 0:
        last = (result.stderr.strip().splitlines() or ["no message"])[-1]
        raise CandidateError(f"the engine does not accept the parameters of {where}: {last}")
    return result.stdout.strip()
