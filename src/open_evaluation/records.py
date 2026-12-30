# SPDX-License-Identifier: AGPL-3.0-or-later
"""The private records folder: the exports that were read, and what each command recorded.

METHOD.md section 14 keeps an export while any rule can still use it. Each record
names the export that its command read, so the records say why one is held.
Nothing here is ever replaced. Only an unfinished lock or correction is ever removed, and an
export with what was made from it, which leaves a record in deletions/.
"""

import contextlib
import errno
import hashlib
import os
import re
import shutil
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from pathlib import Path, PurePosixPath
from typing import Literal

from . import OpenEvalError
from .cycle_plan import cycle_label
from .dataset import MATCHES_FILE, data_version
from .estimates import ESTIMATES_FILE
from .paths import private_path
from .typed_json import JsonError, decode, encode
from .window_counts import COUNTS_FILE

LOCK_FILE = "lock.json"
HISTORY_FILE = "history.csv"
RUN_FILE = "run.json"
_DATA_VERSION = re.compile("[0-9a-f]{12}")
_DELETION = re.compile(r"[0-9a-f]{12}-[0-9]{4}-[0-9]{2}-[0-9]{2}\.json")
_ESTIMATES = re.compile(r"estimates-[0-9a-f]{12}\.csv")
_COUNT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\.json")
_COMMIT = "[0-9a-f]{40}|[0-9a-f]{64}"
_CYCLE = re.compile(rf"cycle-([0-9]{{2,}})(\.pending-(?:{_COMMIT}))?")
_LOCK_PART = re.compile(r"lock\.json|history\.csv|\.new-.+")
# The parts with a folder for each cycle that is only made once its lock is finished.
_OF_LOCKED = ("counts", "monitoring", "scores", "notes", "corrections")
_PARTS = re.compile("|".join(("exports", "locks", *_OF_LOCKED, "deletions")))
_RUN = re.compile("run-([1-9][0-9]*)")
_CORRECTION = re.compile(r"r([1-9][0-9]*)\.json")
_NOTE = re.compile(r"note-([1-9][0-9]*)\.json")
_PENDING_CORRECTION = re.compile(r"r([1-9][0-9]*)\.pending-([0-9a-f]+)\.json")
# What can hold a code and is made from an export. The rest of a run is its record, its report
# and its sums by longest break, which hold no code.
_DERIVED = re.compile(
    r"locks/cycle-[0-9]{2,}(\.pending-[0-9a-f]+)?/(history\.csv|\.new-[^/]+)"
    r"|scores/cycle-[0-9]{2,}/run-[1-9][0-9]*/(?!(run\.json|failure\.txt|break-totals\.json|report)(/|$)).+"
)

_WHEN_BY_HAND = (
    "If the exports were deleted by hand, make the folder exports with an empty folder in it that "
    "has the data version of one of them as its name"
)

Rule = Literal["next-count", "after-report", "eighteen-months"]
RULES: dict[Rule, str] = {
    "next-count": "a weekly export goes at the next weekly count",
    "after-report": "an export goes 90 days after the last report of its cycle, or after the cycle "
    "was declared ended",
    "eighteen-months": "no export is kept more than 18 months",
}


class RecordsError(OpenEvalError):
    """The records folder does not hold what is needed, or cannot be used."""


class MissingExportError(RecordsError):
    """A record names an export that is not kept any more."""


class DeletedExportError(MissingExportError):
    """The export was deleted under a rule of METHOD.md, section 14, and that is recorded."""


class ExistingRecordError(RecordsError):
    """A record is already there, and it stands."""


@dataclass(frozen=True)
class Export:
    """The bytes of an export, read once so that every use sees the same ones.

    Only the export that a cycle is scored on has its counts read, and its estimates when it has
    any.
    """

    matches: bytes
    counts: bytes | None = None
    estimates: bytes | None = None

    @property
    def matches_sha256(self) -> str:
        return hashlib.sha256(self.matches).hexdigest()

    @property
    def counts_sha256(self) -> str | None:
        return None if self.counts is None else hashlib.sha256(self.counts).hexdigest()

    @property
    def estimates_sha256(self) -> str | None:
        return None if self.estimates is None else hashlib.sha256(self.estimates).hexdigest()

    @property
    def data_version(self) -> str:
        return data_version(self.matches)


@dataclass(frozen=True)
class Deletion:
    """An export that a rule had deleted. files are the places in the records folder of all
    that went, in the order in which they went, with the matches last.
    """

    data_version: str
    matches_sha256: str
    first_day: date
    deleted_at: datetime
    rule: Rule
    files: tuple[str, ...]

    @property
    def deleted_on(self) -> date:
        return self.deleted_at.astimezone(UTC).date()


def read_export(data: Path) -> Export:
    """The export in a data folder. Raises PrivatePathError if any of it is inside a checkout."""
    [matches] = _private_files(data, MATCHES_FILE)
    return Export(matches.read_bytes())


def read_scoring_export(data: Path) -> Export:
    """The export that a cycle is scored on, which has its counts too, and can have estimates."""
    matches, counts, estimates = _private_files(data, MATCHES_FILE, COUNTS_FILE, ESTIMATES_FILE)
    if not is_there(data / COUNTS_FILE):
        raise RecordsError(f"{data} has no {COUNTS_FILE}, so the export is not complete")
    return Export(
        matches.read_bytes(),
        counts.read_bytes(),
        estimates.read_bytes() if is_there(data / ESTIMATES_FILE) else None,
    )


def _private_files(data: Path, *names: str) -> list[Path]:
    """The paths of these files, all checked before any is read, because one can be a symlink."""
    folder = private_path(data)
    return [private_path(folder / name) for name in names]


def is_there(path: Path) -> bool:
    """Whether the name is taken. A broken link is an error to read, not a missing file."""
    return path.exists() or path.is_symlink()


def counts_file(sha256: str) -> str:
    """What the chain counts with this hash are called beside their export."""
    return f"window_counts-{sha256[:12]}.json"


def estimates_file(sha256: str) -> str:
    """What the players' own estimates with this hash are called beside their export."""
    return f"estimates-{sha256[:12]}.csv"


def is_estimates_file(name: str) -> bool:
    """Whether a file beside an export has the name that estimates_file gives."""
    return _ESTIMATES.fullmatch(name) is not None


def open_records(records: Path, data: Path | None = None) -> "Records":
    """The records folder, which is outside every checkout and apart from the data folder.

    A command that reads no data folder gives none.
    """
    root = private_path(records)
    if data is None:
        return Records(root)
    exports = private_path(data)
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
        if export.counts is not None:
            # Two exports can hold the same matches and different counts.
            self._keep(folder / counts_file(export.counts_sha256), export.counts)
        if export.estimates is not None:
            self._keep(folder / estimates_file(export.estimates_sha256), export.estimates)

    def exports(self) -> dict[str, frozenset[str]]:
        """The file names of each kept export, by data version."""
        return {
            folder.name: frozenset(path.name for path in _listed(self._checked(folder)))
            for folder in _listed(self._checked(self.root / "exports"))
            if _DATA_VERSION.fullmatch(folder.name)
        }

    def cycles(self) -> list[int]:
        """Every cycle that any part of the records has a folder of."""
        parts = [self._checked(self.root / part) for part in ("locks", *_OF_LOCKED)]
        names = (path.name for part in parts for path in _listed(part))
        found = (_cycle_of(name, unfinished=True) for name in names)
        return sorted({cycle for cycle in found if cycle is not None})

    def kept_export(
        self,
        data_version: str,
        matches_sha256: str,
        counts_sha256: str | None = None,
        estimates_sha256: str | None = None,
    ) -> Export:
        """The export with these hashes, as it was kept. That of a lock has its matches alone."""
        folder = self._checked(self.root / "exports" / data_version)
        export = Export(
            self._kept(folder / MATCHES_FILE, matches_sha256),
            None
            if counts_sha256 is None
            else self._kept(folder / counts_file(counts_sha256), counts_sha256),
            None
            if estimates_sha256 is None
            else self._kept(folder / estimates_file(estimates_sha256), estimates_sha256),
        )
        if export.data_version != data_version:
            raise RecordsError(f"{folder} holds data version {export.data_version}")
        return export

    def export_folder(self, data_version: str) -> Path:
        return self.root / "exports" / data_version

    def kept_files(
        self,
        data_version: str,
        matches_sha256: str,
        counts_sha256: str | None,
        estimates_sha256: str | None = None,
    ) -> bytes | None:
        """The matches of an export, or None when they were deleted.

        Raises RecordsError when the disk of one is only away for now, because its codes are
        then unknown and not gone. Every file that is still there must be the one with its
        hash, the counts and the estimates too.
        """
        folder = self._checked(self.root / "exports" / data_version)
        matches = self._kept_if_there(folder / MATCHES_FILE, matches_sha256)
        if counts_sha256 is not None:
            self._kept_if_there(folder / counts_file(counts_sha256), counts_sha256)
        if estimates_sha256 is not None:
            self._kept_if_there(folder / estimates_file(estimates_sha256), estimates_sha256)
        return matches

    def kept_matches(self, data_version: str, matches_sha256: str) -> bytes:
        """The matches of a kept export. Raises MissingExportError when they were deleted.

        That is a DeletedExportError when a rule had them deleted.
        """
        folder = self._checked(self.root / "exports" / data_version)
        matches = self._kept_if_there(folder / MATCHES_FILE, matches_sha256)
        if matches is None:
            self._refuse_deleted(folder / MATCHES_FILE)
            raise MissingExportError(f"{folder / MATCHES_FILE} was deleted")
        if matches_sha256[:12] != data_version:
            raise RecordsError(f"{folder} holds another data version")
        return matches

    def deletions(self, data_version: str) -> list[Deletion]:
        """The recorded deletions of an export, the latest last."""
        found = []
        for path in _listed(self._checked(self.root / "deletions")):
            if not path.name.startswith(f"{data_version}-"):
                continue
            with _refusal_named(path):
                data = path.read_bytes()
            try:
                one = decode(Deletion, data)
            except JsonError as error:
                raise RecordsError(f"{path}: {error}") from None
            if self._deletion_file(one) != path or one.matches_sha256[:12] != data_version:
                raise RecordsError(f"{path} is not named after what it holds")
            found.append(one)
        return found

    def delete_export(self, deletion: Deletion) -> None:
        """Record a deletion, and then remove its files for good, those of the export last.

        All is checked before anything changes. A deletion that stopped halfway is finished by
        another one of what is left.
        """
        paths = self._deletable(deletion)
        record = self._deletion_file(deletion)
        self._checked(record.parent)
        try:
            _write_new(record, encode(deletion))
        except ExistingRecordError:
            [there] = [
                one
                for one in self.deletions(deletion.data_version)
                if one.deleted_on == deletion.deleted_on
            ]
            same = replace(there, files=deletion.files, deleted_at=deletion.deleted_at) == deletion
            if not same or not set(deletion.files) <= set(there.files):
                raise ExistingRecordError(
                    f"{record} already has a record of another deletion on this day. "
                    "Run this again on the next day in UTC"
                ) from None
        self._flush_names(record.parent)
        folder = self.export_folder(deletion.data_version)
        for made_from_it in (True, False):
            for path in paths:
                if (path.parent != folder) == made_from_it:
                    path.unlink(missing_ok=True)
                    # The disk has to lose the name before a later step can.
                    _flush(path.parent)
        if folder.is_dir():
            folder.rmdir()
            _flush(folder.parent)

    def check_exports_folder(self) -> None:
        """Refuse to delete through a link, whose files are of another place."""
        exports = self.root / "exports"
        if exports.is_symlink():
            raise RecordsError(
                f"{exports} is a link, so nothing is deleted. Make it an ordinary folder inside "
                "the records folder, with the exports in it, and run this again"
            )

    def check_deletion(self, deletion: Deletion) -> None:
        """Refuse a deletion that delete_export would refuse, before anything changes."""
        self._deletable(deletion)

    def made_from(self, folder: Path) -> list[Path]:
        """What a lock or a run has in its folder that can hold a code of its export."""
        return [
            path
            for path in sorted(folder.rglob("*"))
            if (path.is_symlink() or not path.is_dir())
            and _DERIVED.fullmatch(path.relative_to(self.root).as_posix())
        ]

    def counts_of(self, data_version: str) -> list[Path]:
        """The chain counts that are kept beside an export."""
        return sorted(self.export_folder(data_version).glob("window_counts-*.json"))

    def beside_matches(self, data_version: str) -> list[Path]:
        """The files that only a run of a score names: the chain counts and the estimates."""
        estimates = self.export_folder(data_version).glob("estimates-*.csv")
        return [*self.counts_of(data_version), *sorted(estimates)]

    def lock_folder(self, cycle: int, commit: str | None = None) -> Path:
        """The folder of a cycle's lock, or of the unfinished one with this commit."""
        return self._checked(self._lock(cycle) if commit is None else self._pending(cycle, commit))

    def _deletion_file(self, deletion: Deletion) -> Path:
        name = f"{deletion.data_version}-{deletion.deleted_on.isoformat()}.json"
        return self.root / "deletions" / name

    def _deletable(self, deletion: Deletion) -> list[Path]:
        """The paths of the files of a deletion, once each is one that it may take."""
        version = deletion.data_version
        if not _DATA_VERSION.fullmatch(version) or deletion.matches_sha256[:12] != version:
            raise RecordsError(f"{version} is not the data version of the export to delete")
        folder = self.export_folder(version)
        self._checked(folder)
        self.check_exports_folder()
        paths = []
        for name in deletion.files:
            path = self.root / name
            inside = PurePosixPath(name)
            of_export = inside.parent == PurePosixPath("exports", version)
            if (
                ".." in inside.parts
                or inside.as_posix() != name
                or not (of_export or _DERIVED.fullmatch(name))
            ):
                raise RecordsError(f"{name} cannot be deleted with export {version}")
            # A link could lead to a file of something else, or out of the records folder.
            if path.resolve() != self.root.resolve() / name or path.is_symlink():
                raise RecordsError(
                    f"{path} is behind a link, so it is not deleted. "
                    "Put the file itself in its place, or remove the link by hand"
                )
            if is_there(path) and not path.is_file():
                raise RecordsError(f"{path} is not a file. Look at it, and move it away by hand")
            paths.append(path)
        for path in _listed(folder):
            if path not in paths:
                raise RecordsError(f"{path} is not among the files to delete")
        matches = folder / MATCHES_FILE
        if matches in paths[:-1]:
            raise RecordsError(f"{matches} must be the last file to delete")
        if is_there(matches):
            _kept(matches, deletion.matches_sha256)
        return paths

    def _kept(self, path: Path, sha256: str) -> bytes:
        try:
            return _kept(path, sha256)
        except MissingExportError:
            self._refuse_deleted(path)
            raise

    def _kept_if_there(self, path: Path, sha256: str) -> bytes | None:
        """The bytes of a kept file, or None once it was deleted. One that is away is refused."""
        try:
            return _kept(path, sha256)
        except MissingExportError:
            self.check_deleted(path)
        return None

    def check_deleted(self, path: Path) -> None:
        """Refuse to take a file of an export that is not there for deleted while it may be away.

        It was deleted when a deletion record lists it, or else by hand. That needs a sign that
        the exports are there: the folder of any export, or a recorded deletion of any export,
        because the last one takes its folder with it.
        """
        _check_deleted(path)
        if self._deletion_of(path) is not None or self.exports() or self._any_deletion():
            return
        raise RecordsError(
            f"{path} is not there, no deletion of it is recorded, and {self.root / 'exports'} "
            f"holds no export. Is its disk there? {_WHEN_BY_HAND}"
        )

    def _any_deletion(self) -> bool:
        files = _listed(self._checked(self.root / "deletions"))
        return any(_DELETION.fullmatch(path.name) for path in files)

    def _deletion_of(self, path: Path) -> Deletion | None:
        """The last recorded deletion that took this file of an export."""
        name = path.relative_to(self.root).as_posix()
        found = [one for one in self.deletions(path.parent.name) if name in one.files]
        return found[-1] if found else None

    def deleted(self, data_version: str) -> str | None:
        """When and why the matches of an export were deleted, if they are gone and recorded."""
        path = self._checked(self.root / "exports" / data_version) / MATCHES_FILE
        deletion = None if is_there(path) else self._deletion_of(path)
        if deletion is None:
            return None
        _check_deleted(path)
        return _told(deletion)

    def deleted_history(self, cycle: int, data_version: str) -> Deletion | None:
        """The deletion that took the history of a cycle's lock, or None while that is there.

        The history can have gone while its lock was unfinished, under that name.
        """
        path = self._checked(self._lock(cycle)) / HISTORY_FILE
        if is_there(path):
            return None
        of_lock = re.compile(
            rf"locks/{re.escape(path.parent.name)}(\.pending-[0-9a-f]+)?/{re.escape(HISTORY_FILE)}"
        )
        found = [
            one for one in self.deletions(data_version) if any(map(of_lock.fullmatch, one.files))
        ]
        return found[-1] if found else None

    def _refuse_deleted(self, path: Path) -> None:
        """Say when and why this file of an export was deleted, if that is recorded."""
        deletion = self._deletion_of(path)
        if deletion is not None:
            _check_deleted(path)
            raise DeletedExportError(_told(deletion))

    def write_count(self, cycle: int, day: date, record: bytes) -> None:
        _write_new(self._checked(self._counts(cycle)) / f"{day.isoformat()}.json", record)

    def counts(self, cycle: int) -> list[bytes]:
        """The count records of a cycle, by date."""
        return [
            path.read_bytes()
            for path in _listed(self._checked(self._counts(cycle)))
            if _COUNT.fullmatch(path.name)
        ]

    def write_monitoring(self, cycle: int, day: date, record: bytes) -> Path:
        """Keep what monitoring found at the count of a day, and give the file's path."""
        folder = self._checked(self._monitoring(cycle))
        _check_folder(folder)
        path = folder / f"{day.isoformat()}.json"
        _write_new(path, record)
        self._flush_names(folder)
        return path

    def monitoring(self, cycle: int) -> dict[date, bytes]:
        """The monitoring records of a cycle by the dates of their counts, in order."""
        found = {}
        for path in _listed(self._checked(self._monitoring(cycle))):
            if _COUNT.fullmatch(path.name):
                try:
                    day = date.fromisoformat(path.stem)
                except ValueError:
                    raise RecordsError(f"{path} is not named after a date") from None
                found[day] = path.read_bytes()
        return found

    def add_note(self, cycle: int, record: bytes) -> int:
        """Keep one more note on a cycle, and give its number, from 1.

        No earlier note is changed, whatever is behind its name.
        """
        folder = self._checked(self._notes(cycle))
        number = max(self._note_numbers(cycle), default=0) + 1
        try:
            _write_new(self.note_file(cycle, number), record)
        except ExistingRecordError:
            raise ExistingRecordError(
                f"another process wrote a note on cycle {cycle} just now. Run note again."
            ) from None
        self._flush_names(folder)
        return number

    def shown_locked(self, cycle: int) -> list[Path]:
        """The folders of a cycle that show that its lock was finished, whatever they hold."""
        folders = (self.root / part / f"cycle-{cycle_label(cycle)}" for part in _OF_LOCKED)
        return [folder for folder in folders if is_there(self._checked(folder))]

    def notes(self, cycle: int) -> dict[int, bytes]:
        """The notes on a cycle, by number and in order. Each file can be a link, as any part."""
        self._checked(self._notes(cycle))
        return {
            number: self._checked(self.note_file(cycle, number)).read_bytes()
            for number in self._note_numbers(cycle)
        }

    def note_file(self, cycle: int, number: int) -> Path:
        return self._notes(cycle) / f"note-{number}.json"

    def _note_numbers(self, cycle: int) -> list[int]:
        names = (_NOTE.fullmatch(path.name) for path in _listed(self._notes(cycle)))
        return sorted(int(match[1]) for match in names if match)

    def locked_cycles(self) -> list[int]:
        """The cycles with a finished lock."""
        found = (_cycle_of(path.name) for path in _listed(self.root / "locks"))
        return sorted(cycle for cycle in found if cycle is not None)

    def lock(self, cycle: int) -> bytes:
        try:
            return (self._lock(cycle) / LOCK_FILE).read_bytes()
        except FileNotFoundError:
            raise RecordsError(f"{self.root} has no lock record of cycle {cycle}") from None

    def history(self, cycle: int) -> bytes:
        """The matches that a cycle's lock fixed as its history."""
        try:
            return (self._lock(cycle) / HISTORY_FILE).read_bytes()
        except FileNotFoundError:
            raise RecordsError(f"{self.root} has no history of cycle {cycle}") from None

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
            if path.name.startswith(prefix) and _cycle_of(path.name, unfinished=True) == cycle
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
        _flush(final.parent)

    def drop_pending(self, cycle: int, commit: str) -> None:
        """Remove an unfinished lock, once its cycle has a finished one."""
        shutil.rmtree(self._checked(self._pending(cycle, commit)), ignore_errors=True)

    def corrections(self, cycle: int) -> dict[int, bytes]:
        """The finished corrections of a cycle's lock record, by number and in order."""
        found = {
            int(match[1]): path
            for path in self._correction_files(cycle)
            if (match := _CORRECTION.fullmatch(path.name))
        }
        kept = {}
        for number in sorted(found):
            with _refusal_named(found[number]):
                kept[number] = found[number].read_bytes()
        return kept

    def correction_at(self, cycle: int, number: int, commit: str) -> bytes | None:
        """The record of a correction whose tag on origin names this commit, or None.

        A relock that stopped after its push left it unfinished, under that commit.
        """
        self._correction_files(cycle)
        final = self._corrections(cycle) / f"r{number}.json"
        # The final one is tried again, because another process can finish it in between.
        for path in (final, self._pending_correction(cycle, number, commit), final):
            with _refusal_named(path):
                data = _read_if_there(path)
                if data is None and path.is_symlink():
                    raise FileNotFoundError(errno.ENOENT, "a broken link")
            if data is not None:
                return data
        return None

    def write_pending_correction(self, cycle: int, number: int, commit: str, record: bytes) -> None:
        """Keep a correction that is not public yet, under the commit that its tag will name.

        The disk holds it on return, because the push that follows cannot be taken back.
        """
        path = self._pending_correction(cycle, number, commit)
        self._keep(path, record)
        self._flush_names(path.parent)

    def pending_corrections(self, cycle: int) -> list[tuple[int, str]]:
        """The number and the commit of each unfinished correction of a cycle, in order."""
        found = (_PENDING_CORRECTION.fullmatch(path.name) for path in self._correction_files(cycle))
        return sorted((int(match[1]), match[2]) for match in found if match)

    def pending_correction(self, cycle: int, number: int, commit: str) -> bytes:
        path = self._pending_correction(cycle, number, commit)
        self._checked(path.parent)
        return path.read_bytes()

    def finish_correction(self, cycle: int, number: int, commit: str) -> None:
        """Make an unfinished correction final, and drop every unfinished one of its number.

        Its own goes last. So after a crash at any step it is still there, and a second run
        can do all of this again.
        """
        self._checked(self._corrections(cycle))
        final = self._corrections(cycle) / f"r{number}.json"
        data = _read_if_there(self._pending_correction(cycle, number, commit))
        if data is None:
            # Another process can have finished it, and then nothing is left to do.
            if is_there(final):
                return
            raise RecordsError(f"{self.root} has no record of correction {number} of cycle {cycle}")
        try:
            _write_new(final, data)
        except ExistingRecordError:
            if final.read_bytes() != data:
                raise ExistingRecordError(
                    f"{self.root} already has another correction {number} of cycle {cycle}"
                ) from None
        others = [
            one for one in self.pending_corrections(cycle) if one[0] == number and one[1] != commit
        ]
        for _, other in (*others, (number, commit)):
            self._pending_correction(cycle, number, other).unlink(missing_ok=True)

    def unlogged_runs(self, cycle: int) -> list[Path]:
        """The folders of runs that have files made from an export, and no record of the run."""
        return [
            path
            for path in _listed(self._checked(self._scores(cycle)))
            if _RUN.fullmatch(path.name) and not is_there(path / RUN_FILE) and self.made_from(path)
        ]

    def strangers(self) -> list[Path]:
        """What has a name that no record leads to, where the files with codes are."""
        locks = self.root / "locks"
        in_locks = _listed(self._checked(locks))
        known = [path for path in in_locks if _cycle_of(path.name, unfinished=True) is not None]
        strange = [path for path in in_locks if path not in known]
        for folder in known:
            strange += [
                path
                for path in _listed(self._checked(folder))
                if not _LOCK_PART.fullmatch(path.name) or path.is_dir()
            ]
        for path in _listed(self._checked(self.root / "scores")):
            if _cycle_of(path.name) is None:
                strange.append(path)
            else:
                strange += _others(self._checked(path), _RUN)
        exports = self._checked(self.root / "exports")
        return [*_others(self.root, _PARTS), *_others(exports, _DATA_VERSION), *strange]

    def add_run(self, cycle: int, record: bytes, expected: int | None = None) -> int:
        """Log a score run before it computes anything, and give its number, from 1.

        With expected, only that number is given, because the record was made for it.
        """
        run = max(self.runs(cycle), default=0) + 1
        taken = ExistingRecordError(
            f"another process logged a run of cycle {cycle} just now. Run score again."
        )
        if expected is not None and run != expected:
            raise taken
        folder = self.run_folder(cycle, run)
        try:
            _write_new(folder / RUN_FILE, record)
        except ExistingRecordError:
            raise taken from None
        _flush(folder.parent)
        return run

    def runs(self, cycle: int) -> dict[int, bytes]:
        """The records of a cycle's logged runs, in order. A folder without one is no run."""
        found = {
            int(match[1]): path / RUN_FILE
            for path in _listed(self._checked(self._scores(cycle)))
            if (match := _RUN.fullmatch(path.name)) and is_there(path / RUN_FILE)
        }
        return {run: found[run].read_bytes() for run in sorted(found)}

    def write_run_file(self, cycle: int, run: int, name: str, data: bytes) -> None:
        """Keep a file of a logged run. The name can hold a subfolder."""
        path = self._run_path(cycle, run, name)
        if not is_there(self.run_folder(cycle, run) / RUN_FILE):
            raise RecordsError(f"{self.root} has no record of run {run} of cycle {cycle}")
        _write_new(path, data)

    def run_file(self, cycle: int, run: int, name: str) -> bytes:
        try:
            return self._run_path(cycle, run, name).read_bytes()
        except FileNotFoundError:
            raise RecordsError(f"run {run} of cycle {cycle} has no {name}") from None

    def flush_run(self, cycle: int, run: int) -> None:
        """Have the disk hold every file of a run, also those that others wrote in its folder."""
        folder = self.run_folder(cycle, run)
        for path in (*folder.rglob("*"), folder):
            _flush(path)

    def counts_folder(self, cycle: int) -> Path:
        return self._checked(self._counts(cycle))

    def scores_folder(self, cycle: int) -> Path:
        return self._checked(self._scores(cycle))

    def run_folder(self, cycle: int, run: int) -> Path:
        return self._checked(self._scores(cycle) / f"run-{run}")

    def _run_path(self, cycle: int, run: int, name: str) -> Path:
        inside = PurePosixPath(name)
        if not inside.parts or inside.is_absolute() or ".." in inside.parts:
            raise RecordsError(f"{name!r} must be a path inside the run folder")
        path = self.run_folder(cycle, run) / inside
        self._checked(path.parent)
        return path

    def _checked(self, folder: Path) -> Path:
        """The folder, once no link leads from it into a checkout or into the export.

        Only the root is checked when the records are opened, and any part of it
        can be a link.
        """
        resolved = private_path(folder)
        if self.data is not None and resolved.is_relative_to(self.data):
            raise RecordsError(f"{folder} and {self.data} must be separate folders")
        return folder

    def _correction_files(self, cycle: int) -> list[Path]:
        """All that the folder of a cycle's corrections holds, or nothing when it was never made."""
        folder = self._corrections(cycle)
        with _refusal_named(folder):
            files = _listed(self._checked(folder))
            if not files:
                # Without the rights to a folder, some versions of Python see none there.
                with contextlib.suppress(FileNotFoundError):
                    folder.lstat()
        return files

    def _keep(self, path: Path, data: bytes) -> None:
        """Write the file, or check that the one already there is the same."""
        self._checked(path.parent)
        try:
            _write_new(path, data)
        except ExistingRecordError:
            if path.read_bytes() != data:
                raise RecordsError(f"{path} is already there as another file") from None

    def _flush_names(self, folder: Path) -> None:
        """Have the disk hold the names of a new folder and of every folder above it in the root.

        A run that was killed can have made them, so it is done whether they are new or not.
        """
        while folder != self.root:
            folder = folder.parent
            _flush(folder)

    def _counts(self, cycle: int) -> Path:
        return self.root / "counts" / f"cycle-{cycle_label(cycle)}"

    def _monitoring(self, cycle: int) -> Path:
        return self.root / "monitoring" / f"cycle-{cycle_label(cycle)}"

    def _notes(self, cycle: int) -> Path:
        return self.root / "notes" / f"cycle-{cycle_label(cycle)}"

    def _scores(self, cycle: int) -> Path:
        return self.root / "scores" / f"cycle-{cycle_label(cycle)}"

    def _lock(self, cycle: int) -> Path:
        return self.root / "locks" / f"cycle-{cycle_label(cycle)}"

    def _corrections(self, cycle: int) -> Path:
        return self.root / "corrections" / f"cycle-{cycle_label(cycle)}"

    def _pending_correction(self, cycle: int, number: int, commit: str) -> Path:
        return self._corrections(cycle) / f"r{number}.pending-{commit}.json"

    def _pending(self, cycle: int, commit: str) -> Path:
        return self.root / "locks" / f"cycle-{cycle_label(cycle)}.pending-{commit}"


def _cycle_of(name: str, *, unfinished: bool = False) -> int | None:
    """The cycle of a folder with exactly the name that this module gives it, or None."""
    found = _CYCLE.fullmatch(name)
    if found is None or (found[2] is not None and not unfinished):
        return None
    cycle = int(found[1])
    return cycle if cycle > 0 and cycle_label(cycle) == found[1] else None


def _others(folder: Path, name: re.Pattern[str]) -> list[Path]:
    """What a folder holds under other names than these."""
    return [path for path in _listed(folder) if not name.fullmatch(path.name)]


def _told(deletion: Deletion) -> str:
    return (
        f"export {deletion.data_version} was deleted on {deletion.deleted_on}: "
        f"{RULES[deletion.rule]} (METHOD.md, section 14)"
    )


def _listed(folder: Path) -> list[Path]:
    """What a folder holds, or nothing when it was never made."""
    _check_folder(folder)
    return sorted(folder.iterdir()) if folder.is_dir() else []


@contextlib.contextmanager
def _refusal_named(path: Path) -> Iterator[None]:
    """Give a RecordsError when the disk refuses a name that is there. It is no missing record."""
    try:
        yield
    except OSError as error:
        why = error.strerror or type(error).__name__
        raise RecordsError(f"{path} cannot be read: {why}. Is its disk there?") from None


def _check_folder(folder: Path) -> None:
    """Refuse a name that is there and leads to no folder, as when its disk is away.

    Its records would else be taken for ones that were never written.
    """
    for part in (folder.parent, folder):
        if is_there(part) and not part.is_dir():
            raise RecordsError(f"{part} cannot be read as a folder. Is its disk there?")


def _kept(path: Path, sha256: str) -> bytes:
    """The bytes of a kept file, once they are the ones that a record names."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise MissingExportError(f"{path} is not there, and a record needs it") from None
    if hashlib.sha256(data).hexdigest() != sha256:
        raise RecordsError(f"{path} is not the file that the record names")
    return data


def _check_deleted(path: Path) -> None:
    """Refuse to call a file of an export deleted when its disk may only be away for now."""
    folder = path.parent
    if not folder.parent.is_dir():
        raise RecordsError(
            f"{folder.parent} cannot be read as a folder. Is its disk there? {_WHEN_BY_HAND}"
        )
    for part in (folder, path):
        if part.is_symlink() and not part.exists():
            raise RecordsError(f"{part} cannot be read: it is a broken link. Is its disk there?")


def _read_if_there(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def write_private(path: Path, data: bytes) -> None:
    """Write a private file that is no record. Raises ExistingRecordError if it exists."""
    _write_new(path, data)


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
    _flush(path.parent)


def _make_folder(folder: Path) -> None:
    """Make the folder and its missing parents, each open to its owner only."""
    if folder.is_dir():
        return
    _make_folder(folder.parent)
    folder.mkdir(mode=0o700, exist_ok=True)


def _flush(path: Path) -> None:
    """Have the disk hold a file, or a folder's new names, so that a crash cannot lose them."""
    handle = os.open(path, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)
