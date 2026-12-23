# SPDX-License-Identifier: AGPL-3.0-or-later
"""Files as a commit holds them, and the sha256 of this package's source.

A lock fixes what is merged, so it reads each file from its commit and never
from the checkout.
"""

import hashlib
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from . import OpenEvalError, __version__
from .paths import git

PACKAGE_FOLDER = "src/open_evaluation"
_VERSION = re.compile(rb'^__version__ = "([^"]+)"$', re.MULTILINE)


class PackageError(OpenEvalError):
    """A commit does not hold this package."""


@dataclass(frozen=True)
class Package:
    """The version of this package and the sha256 of its source."""

    version: str
    sha256: str


def files_at(repo: Path, commit: str, *paths: str) -> dict[str, bytes]:
    """The files at these paths in the commit, and those in them when a path is a folder.

    A path that the commit does not have is left out.
    """
    listed = git(repo, "ls-tree", "-r", "-z", "--full-tree", commit, "--", *paths)
    entries = [entry.partition(b"\t") for entry in listed.split(b"\0") if entry]
    blobs = {os.fsdecode(name): info.split()[2] for info, _, name in entries if b" blob " in info}
    if not blobs:
        return {}
    output = git(repo, "cat-file", "--batch", stdin=b"\n".join(blobs.values()) + b"\n")
    files: dict[str, bytes] = {}
    position = 0
    for name in blobs:
        # Each blob is a line that ends with its size, then its bytes and a line break.
        start = output.index(b"\n", position) + 1
        size = int(output[position:start].split()[2])
        files[name] = output[start : start + size]
        position = start + size + 1
    return files


def _source_sha256(files: Mapping[str, bytes]) -> str:
    """The sha256 over the sorted lines that sha256sum prints for these files."""
    lines = sorted(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in files.items())
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def package_at(repo: Path, commit: str) -> Package:
    """This package as the commit holds it."""
    files = files_at(repo, commit, PACKAGE_FOLDER)
    version = _VERSION.search(files.get(f"{PACKAGE_FOLDER}/__init__.py", b""))
    if version is None:
        raise PackageError(f"commit {commit} has no {PACKAGE_FOLDER} with a version")
    return Package(version[1].decode(), _source_sha256(files))


def running_package() -> Package:
    """This package as Python runs it now."""
    folder = Path(__file__).parent
    files = {
        f"{PACKAGE_FOLDER}/{path.relative_to(folder).as_posix()}": path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }
    return Package(__version__, _source_sha256(files))
