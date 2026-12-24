# SPDX-License-Identifier: AGPL-3.0-or-later
"""The engine release a new lock takes up, and the check that it is the one installed.

METHOD.md section 4 names the release. release.json records it.
"""

import base64
import hashlib
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import TYPE_CHECKING

import open_engine
from open_engine import Config, ConfigError

from . import OpenEvalError
from .typed_json import JsonError, decode

# lock_record imports this module by way of cycle_plan.
if TYPE_CHECKING:
    from .lock_record import EngineLock

DISTRIBUTION = "openpickleball-engine"


@dataclass(frozen=True)
class Release:
    """The four fields of release.json."""

    engine_version: str
    wheel_sha256: str
    parameter_set: str
    parameter_fingerprint: str


@dataclass(frozen=True)
class EngineRecord:
    """A release that is installed, with the digest of its files for a lock."""

    release: Release
    installed_files_sha256: str


class ReleaseFileError(OpenEvalError):
    """release.json does not hold a release."""


class EngineMismatchError(OpenEvalError):
    """The installed engine is not the recorded release."""


def read_release(path: Path) -> Release:
    return parse_release(path.read_bytes(), str(path))


def parse_release(data: bytes, where: str) -> Release:
    """The release in a release.json with these bytes. where names it in a message."""
    try:
        return decode(Release, data)
    except JsonError as error:
        raise ReleaseFileError(f"{where}: {error}") from None


def same_release(one: Release, other: Release) -> bool:
    """Whether two releases are the same in the sense of METHOD.md section 9.

    These three values together fix every prediction. The name of the parameter
    set does not.
    """
    return (one.engine_version, one.wheel_sha256, one.parameter_fingerprint) == (
        other.engine_version,
        other.wheel_sha256,
        other.parameter_fingerprint,
    )


def files_digest(files: Mapping[str, bytes]) -> str:
    """The digest of an engine's files, given by their paths inside its package folder.

    A wheel gives the same digest as the engine installed from it.
    """
    lines = sorted(f"{name},{hashlib.sha256(data).hexdigest()}\n" for name, data in files.items())
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def check_engine(release: Release, uv_lock: Path) -> EngineRecord:
    """The record of the installed engine. Raises EngineMismatchError unless it is the release."""
    return check_engine_against(release, uv_lock.read_bytes(), str(uv_lock))


def check_engine_against(release: Release, uv_lock: bytes, where: str) -> EngineRecord:
    """check_engine for a uv.lock with these bytes. where names it in a message."""
    _check_version(release.engine_version)
    # Installers write this file for every source other than the package index.
    if metadata.distribution(DISTRIBUTION).read_text("direct_url.json") is not None:
        raise EngineMismatchError("the installed engine is not from the package index")
    wheel = _locked_wheel(uv_lock, where, release.engine_version)
    if wheel != release.wheel_sha256:
        raise EngineMismatchError(
            f"{where} has the engine wheel sha256 {wheel}, not {release.wheel_sha256}"
        )
    _published(release.parameter_set, release.parameter_fingerprint)
    return EngineRecord(release, _checked_files())


def check_installed(engine: "EngineLock") -> Config:
    """The parameters of a locked release, once the installed engine is that release.

    A lock names the digest of the installed files, so this needs no uv.lock.
    """
    _check_version(engine.version)
    cfg = _published(engine.parameter_set, engine.parameter_fingerprint)
    digest = _checked_files()
    if digest != engine.installed_files_sha256:
        raise EngineMismatchError(
            f"the files of the installed engine have the digest {digest}, "
            f"not {engine.installed_files_sha256}"
        )
    return cfg


def _check_version(version: str) -> None:
    installed = metadata.version(DISTRIBUTION)
    if installed != version:
        raise EngineMismatchError(f"the installed engine is version {installed}, not {version}")


def _published(name: str, fingerprint: str) -> Config:
    """The installed engine's parameter set with this name, once it has the fingerprint."""
    try:
        cfg = Config.published(name)
    except ConfigError:
        raise EngineMismatchError(f"the installed engine has no parameter set {name}") from None
    found = cfg.parameter_fingerprint()
    if found != fingerprint:
        raise EngineMismatchError(
            f"parameter set {name} has the fingerprint {found}, not {fingerprint}"
        )
    return cfg


def _locked_wheel(uv_lock: bytes, where: str, version: str) -> str:
    """The sha256 of the one engine wheel that uv.lock takes from the package index."""
    try:
        packages = tomllib.loads(uv_lock.decode()).get("package", [])
    except ValueError:
        raise EngineMismatchError(f"{where} is not a valid lock file") from None
    wheels = [
        wheel["hash"]
        for package in packages
        if package["name"] == DISTRIBUTION
        and package["version"] == version
        and "registry" in package["source"]
        for wheel in package.get("wheels", [])
    ]
    if len(wheels) != 1:
        raise EngineMismatchError(
            f"{where} must have one wheel of engine {version} from the package index"
        )
    return wheels[0].removeprefix("sha256:")


def _checked_files() -> str:
    """The digest of the engine's files, once each is the one its wheel recorded.

    An install that was edited can still give the right version. The folder read
    is the one Python imports the engine from.
    """
    folder = Path(open_engine.__file__).parent
    found = {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    recorded = {
        file.relative_to(folder.name).as_posix(): file.hash.value
        for file in metadata.files(DISTRIBUTION) or []
        if file.parts[0] == folder.name and file.hash is not None
    }
    # RECORD holds base64 without its padding.
    actual = {
        name: base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
        for name, data in found.items()
    }
    differ = sorted(
        name for name in found.keys() | recorded.keys() if actual.get(name) != recorded.get(name)
    )
    if differ:
        listed = ", ".join(f"{folder.name}/{name}" for name in differ)
        raise EngineMismatchError(f"the installed engine differs from its wheel in {listed}")
    return files_digest(found)
