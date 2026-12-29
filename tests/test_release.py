# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import shutil
from dataclasses import asdict, replace
from pathlib import Path

import open_engine
import pytest

from open_evaluation.release import (
    EngineMismatchError,
    Release,
    ReleaseFileError,
    check_engine,
    files_digest,
    read_release,
    same_release,
)

ROOT = Path(__file__).parent.parent
UV_LOCK = ROOT / "uv.lock"
RELEASE = Release(
    engine_version="1.2.0",
    wheel_sha256="38e4f0bbd3512075ed24e017697968b3e3760eae27834d22f452664a7b542ff8",
    parameter_set="v2",
    parameter_fingerprint="90cd033631e6dc04",
)
# METHOD.md section 4 names this digest.
FILES_SHA256 = "772b643126fe4f2cdd79ca4222cb4278396c55ac4a2c4f30e37545bf544b9e5f"
VERSION = f'version = "{RELEASE.engine_version}"'  # its line in uv.lock


@pytest.fixture
def engine_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A copy of the installed engine, which the check then takes for the installed one."""
    copy = tmp_path / "open_engine"
    shutil.copytree(Path(open_engine.__file__).parent, copy)
    monkeypatch.setattr(open_engine, "__file__", str(copy / "__init__.py"))
    return copy


def test_the_repository_records_the_installed_engine() -> None:
    release = read_release(ROOT / "release.json")
    assert release == RELEASE
    record = check_engine(release, UV_LOCK)
    assert record.release == release
    assert record.installed_files_sha256 == FILES_SHA256


@pytest.mark.parametrize(
    ("change", "named"),
    [
        ({"engine_version": "1.0.1"}, f"version {RELEASE.engine_version}, not 1.0.1"),
        ({"wheel_sha256": "0" * 64}, "wheel sha256"),
        ({"parameter_set": "v0"}, "parameter set v0"),
        ({"parameter_fingerprint": "0" * 16}, f"fingerprint {RELEASE.parameter_fingerprint}"),
    ],
)
def test_every_field_is_checked(change: dict[str, str], named: str) -> None:
    with pytest.raises(EngineMismatchError, match=named):
        check_engine(replace(RELEASE, **change), UV_LOCK)


def test_a_copy_with_the_same_files_passes(engine_copy: Path) -> None:
    (engine_copy / "__pycache__" / "more.pyc").write_bytes(b"cache")
    assert check_engine(RELEASE, UV_LOCK).installed_files_sha256 == FILES_SHA256


def test_an_edited_engine_file_is_found(engine_copy: Path) -> None:
    with (engine_copy / "winprob.py").open("a") as file:
        file.write("# edited\n")
    with pytest.raises(EngineMismatchError, match=r"open_engine/winprob\.py"):
        check_engine(RELEASE, UV_LOCK)


def test_an_added_or_missing_engine_file_is_found(engine_copy: Path) -> None:
    (engine_copy / "extra.py").write_text("")
    with pytest.raises(EngineMismatchError, match=r"open_engine/extra\.py"):
        check_engine(RELEASE, UV_LOCK)
    (engine_copy / "extra.py").unlink()
    (engine_copy / "py.typed").unlink()
    with pytest.raises(EngineMismatchError, match=r"open_engine/py\.typed"):
        check_engine(RELEASE, UV_LOCK)


def test_an_engine_installed_from_elsewhere_is_refused(
    engine_copy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An installer writes direct_url.json for a folder, a file or a repository, but not
    # for the package index. Such an install has a wheel record that fits its own files.
    [info] = Path(open_engine.__path__[0]).parent.glob("openpickleball_engine-*.dist-info")
    copy = engine_copy.parent / info.name
    shutil.copytree(info, copy)
    monkeypatch.syspath_prepend(engine_copy.parent)
    assert check_engine(RELEASE, UV_LOCK).installed_files_sha256 == FILES_SHA256
    (copy / "direct_url.json").write_text('{"url": "file:///engine", "dir_info": {}}')
    with pytest.raises(EngineMismatchError, match="not from the package index"):
        check_engine(RELEASE, UV_LOCK)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (f'name = "openpickleball-engine"\n{VERSION}', f'name = "other"\n{VERSION}'),
        (f'name = "openpickleball-engine"\n{VERSION}\nsource = {{ registry =',
         f'name = "openpickleball-engine"\n{VERSION}\nsource = {{ url ='),
        ("[[package]]", "[[package"),
    ],
)  # fmt: skip
def test_a_lock_file_without_the_package_index_wheel_is_refused(
    old: str, new: str, tmp_path: Path
) -> None:
    text = UV_LOCK.read_text()
    assert old in text
    changed = tmp_path / "uv.lock"
    changed.write_text(text.replace(old, new))
    with pytest.raises(EngineMismatchError, match=r"uv\.lock"):
        check_engine(RELEASE, changed)


@pytest.mark.parametrize(
    "content",
    [
        "{",
        "[]",
        json.dumps(asdict(RELEASE) | {"note": "x"}),
        json.dumps({"engine_version": "1.0.0"}),
        json.dumps(asdict(RELEASE) | {"engine_version": 1}),
    ],
)
def test_a_release_file_needs_exactly_its_four_fields(content: str, tmp_path: Path) -> None:
    path = tmp_path / "release.json"
    path.write_text(content)
    with pytest.raises(ReleaseFileError, match=r"release\.json"):
        read_release(path)


def test_the_digest_can_be_made_from_files_and_their_bytes() -> None:
    folder = Path(open_engine.__file__).parent
    files = {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    assert files_digest(files) == FILES_SHA256


@pytest.mark.parametrize(
    ("change", "same"),
    [
        ({}, True),
        # The set's name fixes no prediction, and its fingerprint does.
        ({"parameter_set": "v2"}, True),
        ({"engine_version": "1.0.1"}, False),
        ({"wheel_sha256": "0" * 64}, False),
        ({"parameter_fingerprint": "0" * 16}, False),
    ],
)
def test_the_same_release_is_three_values(change: dict[str, str], same: bool) -> None:
    assert same_release(RELEASE, replace(RELEASE, **change)) is same
