# SPDX-License-Identifier: AGPL-3.0-or-later
"""The private records folder: the exports that were read, and each count and lock.

METHOD.md section 14 keeps an export while any rule can still use it. Each count
and lock record names the export it read, so the records say why one is held.
Nothing here is ever replaced, and only an unfinished lock is ever removed.
"""

import hashlib
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import OpenEvalError
from .cycle_plan import cycle_label
from .dataset import MATCHES_FILE, data_version
from .paths import private_path
from .withheld import WITHHELD_FILE

LOCK_FILE = "lock.json"
HISTORY_FILE = "history.csv"
_COUNT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\.json")
_LOCKED = re.compile("cycle-([0-9]{2,})")


class RecordsError(OpenEvalError):
    """The records folder does not hold what is needed, or cannot be used."""


class ExistingRecordError(RecordsError):
    """A record is already there, and it stands."""


@dataclass(frozen=True)
class Export:
    """The bytes of an export, read once so that every use sees the same ones."""

    matches: bytes
    withheld: bytes | None

    @property
    def matches_sha256(self) -> str:
        return hashlib.sha256(self.matches).hexdigest()

    @property
    def withheld_sha256(self) -> str | None:
        return None if self.withheld is None else hashlib.sha256(self.withheld).hexdigest()

    @property
    def data_version(self) -> str:
        return data_version(self.matches)


def read_export(data: Path) -> Export:
    """The export in a data folder. Raises PrivatePathError if any of it is inside a checkout."""
    folder = private_path(data)
    # Both files are checked before either is read, because one can be a symlink.
    matches = private_path(folder / MATCHES_FILE)
    link = folder / WITHHELD_FILE
    withheld = private_path(link)
    # A broken link is an error, not a folder without the file.
    present = link.exists() or link.is_symlink()
    return Export(matches.read_bytes(), withheld.read_bytes() if present else None)


def open_records(records: Path, data: Path) -> "Records":
    """The records folder, which is outside every checkout and apart from the data folder."""
    root, exports = private_path(records), private_path(data)
    if root.is_relative_to(exports) or exports.is_relative_to(root):
        raise RecordsError(f"{records} and {data} must be separate folders")
    return Records(root, exports)


@dataclass(frozen=True)
class Records:
    """A records folder. Its parts are made when something is first written.

    data is the folder that the export is read from, which no record may reach.
    """

    root: Path
    data: Path | None = None

    def keep_export(self, export: Export) -> None:
        folder = self.root / "exports" / export.data_version
        self._keep(folder / MATCHES_FILE, export.matches)
        if export.withheld is not None:
            # Two exports can hold the same matches and different withheld ones.
            version = data_version(export.withheld)
            self._keep(folder / f"withheld-{version}.csv", export.withheld)

    def write_count(self, cycle: int, day: date, record: bytes) -> None:
        _write_new(self._checked(self._counts(cycle)) / f"{day.isoformat()}.json", record)

    def counts(self, cycle: int) -> list[bytes]:
        """The count records of a cycle, by date."""
        return [
            path.read_bytes()
            for path in _listed(self._checked(self._counts(cycle)))
            if _COUNT.fullmatch(path.name)
        ]

    def locked_cycles(self) -> list[int]:
        """The cycles with a finished lock."""
        found = (_LOCKED.fullmatch(path.name) for path in _listed(self.root / "locks"))
        return sorted(int(match[1]) for match in found if match)

    def lock(self, cycle: int) -> bytes:
        try:
            return (self._lock(cycle) / LOCK_FILE).read_bytes()
        except FileNotFoundError:
            raise RecordsError(f"{self.root} has no lock record of cycle {cycle}") from None

    def write_pending(self, cycle: int, commit: str, record: bytes, history: bytes) -> None:
        """Keep a lock that is not public yet, under the commit that its tag will name.

        The same record can be there already, in full or in part, from another run
        with the same commit. Another record is refused.
        """
        folder = self._pending(cycle, commit)
        self._keep(folder / HISTORY_FILE, history)
        self._keep(folder / LOCK_FILE, record)

    def pending(self, cycle: int) -> list[str]:
        """The commits of the unfinished locks of a cycle."""
        prefix = self._pending(cycle, "").name
        return [
            path.name.removeprefix(prefix)
            for path in _listed(self.root / "locks")
            if path.name.startswith(prefix)
        ]

    def pending_lock(self, cycle: int, commit: str) -> bytes:
        return (self._pending(cycle, commit) / LOCK_FILE).read_bytes()

    def finish(self, cycle: int, commit: str) -> None:
        """Make an unfinished lock the cycle's lock record, unless another run just did."""
        pending = self._checked(self._pending(cycle, commit))
        final = self._checked(self._lock(cycle))
        if final.exists():
            if self.lock(cycle) != self.pending_lock(cycle, commit):
                raise ExistingRecordError(f"{self.root} already has a lock record of cycle {cycle}")
            self.drop_pending(cycle, commit)
            return
        pending.rename(final)
        _flush_folder(final.parent)

    def drop_pending(self, cycle: int, commit: str) -> None:
        """Remove an unfinished lock, once its cycle has a finished one."""
        shutil.rmtree(self._checked(self._pending(cycle, commit)), ignore_errors=True)

    def _checked(self, folder: Path) -> Path:
        """The folder, once no link leads from it into a checkout or into the export.

        Only the root is checked when the records are opened, and any part of it
        can be a link.
        """
        resolved = private_path(folder)
        if self.data is not None and resolved.is_relative_to(self.data):
            raise RecordsError(f"{folder} and {self.data} must be separate folders")
        return folder

    def _keep(self, path: Path, data: bytes) -> None:
        """Write the file, or check that the one already there is the same."""
        self._checked(path.parent)
        try:
            _write_new(path, data)
        except ExistingRecordError:
            if path.read_bytes() != data:
                raise RecordsError(f"{path} is already there as another file") from None

    def _counts(self, cycle: int) -> Path:
        return self.root / "counts" / f"cycle-{cycle_label(cycle)}"

    def _lock(self, cycle: int) -> Path:
        return self.root / "locks" / f"cycle-{cycle_label(cycle)}"

    def _pending(self, cycle: int, commit: str) -> Path:
        return self.root / "locks" / f"cycle-{cycle_label(cycle)}.pending-{commit}"


def _listed(folder: Path) -> list[Path]:
    return sorted(folder.iterdir()) if folder.is_dir() else []


def _write_new(path: Path, data: bytes) -> None:
    """Write a file that is then complete or absent. Raises ExistingRecordError if it exists."""
    _make_folder(path.parent)
    # Only the owner can read what mkstemp makes.
    handle, name = tempfile.mkstemp(prefix=".new-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        # Unlike a rename, a link fails when the name is taken.
        path.hardlink_to(temporary)
    except FileExistsError:
        raise ExistingRecordError(f"{path} is already there") from None
    finally:
        temporary.unlink()
    _flush_folder(path.parent)


def _make_folder(folder: Path) -> None:
    """Make the folder and its missing parents, each open to its owner only."""
    if folder.is_dir():
        return
    _make_folder(folder.parent)
    folder.mkdir(mode=0o700, exist_ok=True)


def _flush_folder(folder: Path) -> None:
    """Have the disk hold the folder's new names, so that a crash cannot lose one."""
    handle = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)
