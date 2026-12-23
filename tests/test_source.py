# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import subprocess
from pathlib import Path

import pytest

import open_evaluation
from conftest import git
from open_evaluation import __version__
from open_evaluation.source import PackageError, files_at, package_at, running_package


@pytest.fixture
def package(repo: Path) -> Path:
    """A repository with a commit that holds a small package."""
    folder = repo / "src/open_evaluation"
    (folder / "sub").mkdir(parents=True)
    (folder / "__init__.py").write_text('__version__ = "3.2.1"\n')
    (folder / "sub/data.bin").write_bytes(b"\0\r\nraw\n")
    (repo / "METHOD.md").write_text("method\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "one")
    return repo


def test_files_are_read_from_the_commit_and_not_the_checkout(package: Path) -> None:
    (package / "METHOD.md").write_text("changed\n")
    assert files_at(package, "HEAD", "METHOD.md", "missing.md") == {"METHOD.md": b"method\n"}
    assert files_at(package, "HEAD", "src") == {
        "src/open_evaluation/__init__.py": b'__version__ = "3.2.1"\n',
        "src/open_evaluation/sub/data.bin": b"\0\r\nraw\n",
    }
    assert files_at(package, "HEAD", "missing.md") == {}


def test_the_package_hash_can_be_repeated_with_standard_tools(package: Path) -> None:
    found = package_at(package, "HEAD")
    command = (
        "git ls-files src/open_evaluation | xargs sha256sum | LC_ALL=C sort | sha256sum | cut -c-64"
    )
    by_hand = subprocess.run(
        ["sh", "-c", command], cwd=package, capture_output=True, text=True, check=True
    )
    assert found.sha256 == by_hand.stdout.strip()
    assert found.version == "3.2.1"


def test_any_change_changes_the_package_hash(package: Path) -> None:
    before = package_at(package, "HEAD").sha256
    (package / "src/open_evaluation/sub/data.bin").rename(package / "src/open_evaluation/data.bin")
    git(package, "add", "-A")
    git(package, "commit", "-qm", "two")
    assert package_at(package, "HEAD").sha256 != before


def test_a_commit_without_the_package_is_refused(package: Path) -> None:
    git(package, "rm", "-rq", "src")
    git(package, "commit", "-qm", "none")
    with pytest.raises(PackageError):
        package_at(package, "HEAD")


def test_the_running_package_is_hashed_from_the_files_python_uses() -> None:
    folder = Path(open_evaluation.__file__).parent
    lines = sorted(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  src/open_evaluation/"
        f"{path.relative_to(folder).as_posix()}\n"
        for path in folder.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    )
    assert running_package().sha256 == hashlib.sha256("".join(lines).encode()).hexdigest()
    assert running_package().version == __version__
