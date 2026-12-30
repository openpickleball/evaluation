# SPDX-License-Identifier: AGPL-3.0-or-later
"""Records of a few cycles and an origin with their tags, to see which exports are due.

All of it is invented, in a temporary folder, and the remote is a local folder.
"""

import json
import os
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time
from pathlib import Path

import pytest

from conftest import git
from export_rows import counts_json, export_csv, export_row
from lock_repo import at
from open_evaluation import retention
from open_evaluation.cli import main
from open_evaluation.count import CountRun, GroupCounts, read_runs
from open_evaluation.cycle_plan import standard_plan
from open_evaluation.lock_record import LockRecord, render_lock
from open_evaluation.monitor_record import MonitorRun, counts_to_monitor
from open_evaluation.records import Export, Records
from open_evaluation.retention import Retention, read_retention
from open_evaluation.run_record import read_run_records
from open_evaluation.score_record import score_record_bytes
from open_evaluation.typed_json import encode
from open_evaluation.window import Stop
from score_repo import ScorePlace
from test_cycle_plan import PARAMETERS
from test_fixed_monitoring import KEPT
from test_lock_record import FIRST as LOCK
from test_run_record import RUN
from test_score_record import NO_CANDIDATE

# Mondays, and the days of the two scores.
FIRST_LOCK, SECOND_LOCK = date(2027, 3, 1), date(2027, 3, 15)
EARLY, LAST = date(2027, 3, 8), date(2027, 3, 22)
SCORED = date(2027, 4, 13)
REPORTED = date(2027, 4, 14)


def an_export(number: int) -> Export:
    return Export(export_csv(export_row(number)))


# What each part of the history below reads.
AT_FIRST_LOCK, WEEKLY, AT_SECOND_LOCK, NEWEST = map(an_export, (1, 2, 3, 4))
_MATCHES = an_export(5).matches
SCORING = Export(
    _MATCHES,
    counts_json(_MATCHES, (date(2027, 3, 2), date(2027, 3, 12)), at(date(2027, 4, 12), hour=12)),
)


def plan(cycle: int, fitted_on: str | None) -> str:
    if fitted_on is None:
        return standard_plan(cycle, "no_plan_merged")[1]
    fitted = {"name": "k_min", "value": 0.05, "data_version": fitted_on, "cutoff": "2027-02-22"}
    fields = {
        "cycle": cycle,
        "rule": "parameter-set",
        "candidate": PARAMETERS,
        "fitted_value": fitted,
        "standard_plan": False,
        "standard_plan_reason": None,
        "reason": None,
    }
    return json.dumps(fields)


def monitored(
    run: CountRun, looks: tuple[int, ...] = (), scored: int = 0, export_kept: bool = True
) -> MonitorRun:
    """A record of monitoring at a count, which looked at these checkpoints."""
    scored = max(scored, *looks) if looks else scored
    [low], [first, _] = KEPT.reliability, KEPT.point_share
    return replace(
        KEPT,
        cycle=run.cycle,
        count_date=run.run_date,
        data_version=run.data_version,
        matches_sha256=run.matches_sha256,
        export_kept=export_kept,
        scored_matches=scored if export_kept else None,
        metrics=KEPT.metrics if scored else (),
        reliability=(replace(low, count=scored),) if scored else (),
        point_share=(replace(first, count=scored),) if scored else (),
        checkpoints=tuple(replace(KEPT.checkpoints[0], matches=look) for look in looks),
    )


@dataclass(frozen=True)
class Kept:
    """The two folders, and the ways in which a test adds to them."""

    folder: Path

    @property
    def repo(self) -> Path:
        return self.folder / "repo"

    @property
    def origin(self) -> Path:
        return self.folder / "origin.git"

    @property
    def store(self) -> Records:
        return Records(self.folder / "records")

    def publish(self, files: dict[str, str | None], day: date = FIRST_LOCK) -> str:
        """Bring files onto origin's main on a day, by a merge as of a pull request."""
        for name, text in files.items():
            path = self.repo / name
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
        # The commit itself was made long before.
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("GIT_COMMITTER_DATE", "2027-01-05T12:00:00+00:00")
            git(self.repo, "switch", "-qc", "side")
            git(self.repo, "add", "-A")
            git(self.repo, "commit", "-q", "--allow-empty", "-m", "Work")
            git(self.repo, "switch", "-q", "main")
            patch.setenv("GIT_COMMITTER_DATE", f"{day}T23:30:00+00:00")
            git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge", "side")
        git(self.repo, "branch", "-qD", "side")
        git(self.repo, "push", "-q", "origin", "main")
        return git(self.repo, "rev-parse", "HEAD").strip()

    def report(self, cycle: int, day: date, name: str = "report.md") -> None:
        """Bring a report onto main. That of the result comes after the result itself."""
        if name == "report.md":
            self._publish_result(cycle)
        self.publish({f"cycles/{cycle:02d}/{name}": f"Report of {day}.\n"}, day)

    def _publish_result(self, cycle: int) -> None:
        """Push the first locked run of the cycle, if there is one, as its result."""
        tag = f"cycle-{cycle:02d}-score"
        runs = read_run_records(self.store, cycle).items()
        locked = [(number, run) for number, run in runs if run.kind == "locked"]
        if not locked or git(self.repo, "tag", "--list", tag):
            return
        number, run = locked[0]
        record = replace(
            NO_CANDIDATE,
            cycle=cycle,
            data_version=run.data_version,
            matches_sha256=run.matches_sha256,
        )
        data = score_record_bytes(record)
        self.store.write_run_file(cycle, number, "report/score.json", data)
        path = self.repo / f"cycles/{cycle:02d}/score.json"
        git(self.repo, "switch", "-qc", "score")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", f"Record the result of cycle {cycle}")
        git(self.repo, "tag", tag)
        git(self.repo, "switch", "-q", "main")
        git(self.repo, "branch", "-qD", "score")
        git(self.repo, "push", "-q", "origin", tag)

    def pending(self, cycle: int, export: Export, day: date, commit: str = "b" * 40) -> None:
        self._write_lock(self._lock_record(cycle, export, day, "c" * 40), export, commit)

    def _lock_record(self, cycle: int, export: Export, day: date, parent: str) -> LockRecord:
        return replace(
            LOCK,
            cycle=cycle,
            commit=parent,
            locked_at=at(day, hour=9),
            lock_date=day,
            data_version=export.data_version,
            matches_sha256=export.matches_sha256,
        )

    def _write_lock(self, record: LockRecord, export: Export, commit: str) -> None:
        self.store.keep_export(export)
        self.store.write_pending(record.cycle, commit, encode(record), b"history")

    def lock(self, cycle: int, export: Export, day: date, fitted_on: str | None = None) -> None:
        """Lock as the command does: the tag names one commit more, which adds lock.md."""
        folder = f"cycles/{cycle:02d}"
        parent = self.publish({f"{folder}/cycle.json": plan(cycle, fitted_on)}, day)
        record = self._lock_record(cycle, export, day, parent)
        tag = f"cycle-{cycle:02d}-lock"
        git(self.repo, "switch", "-qc", "lock")
        (self.repo / folder / "lock.md").write_text(render_lock(record))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", f"Lock cycle {cycle}")
        git(self.repo, "tag", tag)
        commit = git(self.repo, "rev-parse", "HEAD").strip()
        git(self.repo, "switch", "-q", "main")
        git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge a lock", "lock")
        git(self.repo, "branch", "-qD", "lock")
        git(self.repo, "push", "-q", "origin", "main", tag)
        self._write_lock(record, export, commit)
        self.store.finish(cycle, commit)

    def count(
        self,
        cycle: int,
        export: Export,
        day: date,
        *,
        stop: bool | Stop = False,
        monitored: bool = True,
        looks: tuple[int, ...] = (),
    ) -> Stop | None:
        """Count as the command does. A stop that an earlier count set is given as it is."""
        if stop is True:
            stop = Stop(date(2027, 3, 12), True, day, export.data_version)
        self.store.keep_export(export)
        run = CountRun(
            cycle=cycle,
            run_at=at(day, hour=8),
            data_version=export.data_version,
            matches_sha256=export.matches_sha256,
            rows_after_run_date=0,
            eligible_in_window=400,
            eligible_by_group=GroupCounts(400, 0, 0, 0),
            missed_mondays=(),
            stop=stop or None,
        )
        self.store.write_count(cycle, day, encode(run))
        if monitored:
            self.monitor(cycle, *looks)
        return run.stop

    def monitor(self, cycle: int, *looks: int) -> None:
        """Record that every count so far was monitored, each with these checkpoints."""
        for run in counts_to_monitor(self.store, cycle)[len(self.store.monitoring(cycle)) :]:
            self.store.write_monitoring(cycle, run.run_date, encode(monitored(run, looks)))

    def runs_of(self, cycle: int) -> list[CountRun]:
        return read_runs(self.store, cycle)

    def monitoring_file(self, cycle: int, day: date) -> Path:
        return self.store.root / f"monitoring/cycle-{cycle:02d}/{day}.json"

    def monitored_as(
        self, cycle: int, day: date, *looks: int, scored: int = 0, export_kept: bool = True
    ) -> None:
        """Have monitoring have found this at the count of a day."""
        [run] = [one for one in read_runs(self.store, cycle) if one.run_date == day]
        record = monitored(run, looks, scored, export_kept)
        self.monitoring_file(cycle, day).write_bytes(encode(record))

    def run(self, cycle: int, export: Export, day: date, **changes: object) -> int:
        """Log a run of the score with what it leaves in its folder."""
        self.store.keep_export(export)
        record = replace(
            RUN,
            kind="locked",
            started_at=datetime.combine(day, time(13), UTC),
            data_version=export.data_version,
            matches_sha256=export.matches_sha256,
            counts_sha256=export.counts_sha256 or "0" * 64,
            estimates_sha256=export.estimates_sha256,
        )
        number = self.store.add_run(cycle, encode(replace(record, **changes)))
        for name in ("submitters.csv", "predictions-locked.csv", "published-sets.json"):
            self.store.write_run_file(cycle, number, name, b"codes")
        for name in ("failure.txt", "report/report.md"):
            self.store.write_run_file(cycle, number, name, b"no code")
        return number

    def read(self, today: date, *keep: str) -> Retention:
        noon = at(today, hour=12)
        return read_retention(self.store.root, self.repo, keep=keep, clock=lambda: noon)[1]

    def state(self) -> tuple[dict[str, bytes], str, str]:
        """Every private file, and every ref of both repositories."""
        return self.state_of_records(), *(
            git(one, "for-each-ref") for one in (self.repo, self.origin)
        )

    def state_of_records(self) -> dict[str, bytes]:
        root = self.store.root
        return {
            path.relative_to(root).as_posix(): path.read_bytes()
            for path in root.rglob("*")
            if path.is_file()
        }

    def written_on(self, export: Export, day: date) -> None:
        """Have the files of an export be of this day."""
        moment = at(day, hour=9).timestamp()
        for path in self.store.export_folder(export.data_version).iterdir():
            os.utime(path, (moment, moment))


def build(folder: Path, first: str = "Start") -> Kept:
    """Cycle 1 with its lock, counts, score and report, and cycle 2 with one count so far."""
    place = Kept(folder)
    git(folder, "init", "-q", "--bare", "-b", "main", str(place.origin))
    git(folder, "init", "-q", "-b", "main", str(place.repo))
    for repository in (place.origin, place.repo):
        git(repository, "config", "protocol.allow", "never")
        git(repository, "config", "protocol.file.allow", "always")
    git(place.repo, "commit", "-q", "--allow-empty", "-m", first)
    git(place.repo, "remote", "add", "origin", str(place.origin))
    place.lock(1, AT_FIRST_LOCK, FIRST_LOCK)
    place.count(1, WEEKLY, EARLY)
    place.count(1, AT_SECOND_LOCK, SECOND_LOCK, stop=True)
    place.lock(2, AT_SECOND_LOCK, SECOND_LOCK)
    place.count(2, NEWEST, LAST)
    place.run(1, SCORING, SCORED)
    place.report(1, REPORTED)
    return place


# Long after the report of cycle 1 stopped holding anything. A Monday.
LATER = date(2027, 9, 6)


def run_command(place: Kept | ScorePlace, today: date, *more: str) -> int:
    """The command itself, with a clock that says noon of a day."""
    noon = at(today, hour=12)
    real = retention.read_retention
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            retention, "read_retention", lambda *a, **given: real(*a, **given, clock=lambda: noon)
        )
        folders = ["--records", str(place.store.root), "--repo", str(place.repo)]
        return main(["delete-exports", *folders, *more])
