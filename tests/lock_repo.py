# SPDX-License-Identifier: AGPL-3.0-or-later
"""A throwaway repository to lock in, whose remote is a local folder.

Its git settings refuse every way to reach a remote except a folder, so no test
can lock for real.
"""

import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from conftest import csv_bytes, git, match_row, withheld_row
from open_evaluation.count import CountRun
from open_evaluation.lock import Locked, run_lock
from open_evaluation.records import Records, read_export
from open_evaluation.terms import HASH_LIST, term_hash
from open_evaluation.typed_json import encode
from open_evaluation.window import Stop

ROOT = Path(__file__).parent.parent
FLAG = "flagged for the owner to confirm"
FIRST_LOCK = date(2027, 3, 1)
TERM = "zebra crossing"
_IGNORED = shutil.ignore_patterns("__pycache__")


def at(day: date, hour: int = 9, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


class FakeClock:
    """Gives a time, and runs an action on one of its calls.

    A lock asks for the time at its start, when it writes its record, and just
    before the push.
    """

    def __init__(
        self,
        now: datetime,
        *,
        on_call: int = 0,
        action: Callable[[], object] = lambda: None,
        then: datetime | None = None,
    ) -> None:
        self.now, self.on_call, self.action, self.then = now, on_call, action, then
        self.calls = 0

    def __call__(self) -> datetime:
        self.calls += 1
        if self.calls == self.on_call:
            self.action()
            self.now = self.then or self.now
        return self.now


@dataclass(frozen=True)
class Place:
    """A checkout, its remote, an export and a records folder."""

    folder: Path

    @property
    def repo(self) -> Path:
        return self.folder / "repo"

    @property
    def origin(self) -> Path:
        return self.folder / "origin.git"

    @property
    def data(self) -> Path:
        return self.folder / "data"

    @property
    def records(self) -> Path:
        return self.folder / "records"

    @property
    def store(self) -> Records:
        return Records(self.records)

    def lock(
        self, cycle: int = 1, clock: Callable[[], datetime] | None = None, **options: object
    ) -> Locked:
        clock = clock or FakeClock(at(FIRST_LOCK))
        return run_lock(self.repo, self.data, self.records, cycle, clock=clock, **options)

    def state(self) -> dict[str, str]:
        """All that a refused lock must leave as it was."""
        self.assert_local()
        return {
            "remote": git(self.origin, "for-each-ref"),
            "refs": git(self.repo, "for-each-ref"),
            "head": git(self.repo, "rev-parse", "HEAD"),
            "branch": git(self.repo, "symbolic-ref", "HEAD"),
            "status": git(self.repo, "status", "--porcelain", "--untracked-files=all"),
            "index": git(self.repo, "ls-files", "-s"),
            "locks": ",".join(path.name for path in (self.records / "locks").glob("*")),
        }

    def assert_local(self) -> None:
        url = Path(git(self.repo, "remote", "get-url", "--push", "origin").strip())
        assert url == self.origin
        assert url.is_dir()

    def merge(self, files: dict[str, str | None], *, pull: bool = True) -> None:
        """Put these files on the remote's main, as a merged pull request does. None deletes."""
        other = self.folder / "other"
        if not other.exists():
            git(self.folder, "clone", "-q", str(self.origin), str(other))
        git(other, "pull", "-q", "--ff-only")
        for name, text in files.items():
            path = other / name
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
        git(other, "add", "-A")
        git(other, "commit", "-qm", "Merge something")
        git(other, "push", "-q", "origin", "HEAD:main")
        if pull:
            git(self.repo, "pull", "-q", "--ff-only", "origin", "main")

    def write_data(self, *rows: dict[str, str]) -> None:
        self.data.mkdir(exist_ok=True)
        (self.data / "matches.csv").write_bytes(csv_bytes(*rows))
        (self.data / "withheld.csv").write_bytes(csv_bytes(withheld_row(9001, 9001)))

    def write_run(self, day: date, stop: Stop | None, cycle: int = 1) -> CountRun:
        """Record a count of the present export, without its 400 matches."""
        export = read_export(self.data)
        run = CountRun(
            cycle=cycle,
            run_at=at(day, hour=8),
            data_version=export.data_version,
            matches_sha256=export.matches_sha256,
            withheld_sha256=export.withheld_sha256,
            rows_after_run_date=0,
            eligible_in_window=400,
            missed_mondays=(),
            stop=stop,
        )
        self.store.write_count(cycle, day, encode(run))
        return run


def build_template(folder: Path) -> Place:
    """A repository with this package and its files on main, ready for the lock of cycle 1."""
    place = Place(folder)
    git(folder, "init", "-q", "--bare", "-b", "main", str(place.origin))
    git(folder, "init", "-q", "-b", "main", str(place.repo))
    settings = {
        "user.name": "Test Maintainer",
        "user.email": "maintainer@example.org",
        "protocol.allow": "never",
        "protocol.file.allow": "always",
    }
    for repository in (place.origin, place.repo):
        for name, value in settings.items():
            git(repository, "config", name, value)
    package = "src/open_evaluation"
    shutil.copytree(ROOT / package, place.repo / package, ignore=_IGNORED)
    for name in ("release.json", "uv.lock", ".gitignore"):
        shutil.copy(ROOT / name, place.repo / name)
    method = (ROOT / "METHOD.md").read_text()
    # Only the owner clears the flags in the real file.
    (place.repo / "METHOD.md").write_text(method.replace(FLAG, "confirmed"))
    (place.repo / HASH_LIST).parent.mkdir()
    (place.repo / HASH_LIST).write_text(f"{term_hash(TERM)}\n")
    git(place.repo, "add", ".")
    git(place.repo, "commit", "-qm", "Start")
    git(place.repo, "remote", "add", "origin", str(place.origin))
    git(place.repo, "push", "-q", "-u", "origin", "main")
    days = [FIRST_LOCK - timedelta(days=9), FIRST_LOCK, FIRST_LOCK + timedelta(days=1)]
    place.write_data(
        *(match_row(number, played_on=str(day)) for number, day in enumerate(days, start=1))
    )
    return place


def copy_place(template: Place, folder: Path) -> Place:
    """A copy of the template with a remote of its own."""
    shutil.copytree(template.folder, folder, dirs_exist_ok=True)
    place = Place(folder)
    git(place.repo, "remote", "set-url", "origin", str(place.origin))
    place.assert_local()
    return place
