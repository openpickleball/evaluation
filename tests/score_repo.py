# SPDX-License-Identifier: AGPL-3.0-or-later
"""A throwaway repository with two locked cycles, of which the first can be scored.

Its remote is a local folder, as in lock_repo.py, so no test can score for real.
"""

import hashlib
import json
import shutil
from collections.abc import Callable, Mapping, Sequence
from copy import copy
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from conftest import csv_bytes, git, match_row, player
from lock_repo import FIRST_LOCK, FakeClock, Place, at, copy_place
from open_evaluation import score_export
from open_evaluation.export_day import export_time
from open_evaluation.package_index import PublishedWheel
from open_evaluation.records import Deletion
from open_evaluation.run_record import RunRecord, read_run_records
from open_evaluation.score import Scored, SubmittersListed, run_score
from open_evaluation.score_record import ScoreRecord, parse_score_record
from open_evaluation.window import Stop

FEW = 20  # resamples
STOP = date(2027, 3, 12)
SECOND_LOCK = date(2027, 3, 15)
SECOND_STOP = date(2027, 3, 26)
THIRD_LOCK = date(2027, 3, 29)
DUE = export_time(STOP, SECOND_LOCK)
NOW = DUE + timedelta(hours=1)
BEFORE_LOCKS = at(date(2027, 2, 1))
# Before every lock of a test, also of those on the stand-in data of 2026.
PUBLISHED = at(date(2026, 1, 5))
LATER = export_time(SECOND_STOP, THIRD_LOCK)
MAIN = "refs/heads/main"
LOCK_TAG, SCORE_TAG = "refs/tags/cycle-01-lock", "refs/tags/cycle-01-score"
BRANCH = "refs/heads/score/cycle-01"
APP = "S-invented-app-1"
_TEAMS = (((1, 2), (3, 4)), ((1, 3), (2, 4)), ((1, 4), (2, 3)))
_SCORES = ("11-5", "9-11", "11-8", "4-11", "11-9")
_TYPES = ("league", "tournament", "rec_verified", "self_reported")


def _doubles(number: int, day: date, group: int, **changes: str) -> dict[str, str]:
    """A match of four of the eight players. Teams, score, type and club follow the number."""
    a, b = (tuple(one + group for one in team) for team in _TEAMS[number % 3])
    kind = _TYPES[number % 4]
    row = match_row(
        number,
        played_on=str(day),
        match_type=kind,
        event="E-TEST-0001" if kind == "tournament" else "",
        club=f"C-TEST-000{1 + number % 2}",
        best_of="1",
        games=_SCORES[number % 5],
        team_a=";".join(map(player, a)),
        team_b=";".join(map(player, b)),
        submitter=player(a[0]),
        submitter_team="A",
    )
    return row | changes


def _days(first: date, last: date, start: int) -> list[dict[str, str]]:
    """Two matches a day, one for each group of four players, numbered from start."""
    count = (last - first).days + 1
    return [
        _doubles(start + 2 * day + half, first + timedelta(days=day), 4 * half)
        for day in range(count)
        for half in (0, 1)
    ]


HISTORY = _days(date(2027, 2, 15), date(2027, 2, 24), 1)
WINDOW = [
    *_days(date(2027, 3, 2), STOP, 101),
    _doubles(201, date(2027, 3, 3), 0),
    _doubles(202, date(2027, 3, 4), 0, scoring="rally", points_to="21", games="21-17"),
    _doubles(203, date(2027, 3, 5), 4, best_of="3", games="11-5;9-11;12-10"),
    _doubles(
        204,
        date(2027, 3, 6),
        0,
        rating_format="singles",
        team_a=player(1),
        team_b=player(5),
        submitter=player(1),
    ),
    _doubles(205, date(2027, 3, 8), 4, submitted_via="app", submitter=APP, submitter_team=""),
]
AFTER = _days(date(2027, 3, 16), SECOND_STOP, 301)
# It counts at the locks and was cancelled before the export. No other match has its club.
CANCELLED = _doubles(90, date(2027, 2, 26), 0, club="C-TEST-0009")
# It was confirmed after the locks.
LATE = _doubles(91, date(2027, 2, 27), 0)
WITHHELD = (
    {"state": "disputed", "chains": 1},
    {"state": "held_duplicate", "chains": 1},
)


def after_the_stop(number: int) -> dict[str, str]:
    """A match of no window, which gives its export a code that no other export has."""
    return _doubles(number, STOP + timedelta(days=1), 0)


# An export that this code cannot read, and that newer code could.
UNREADABLE = (*HISTORY, WINDOW[0] | {"games": "x"})


def read_the_unreadable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand for newer code, which can read the games that this code cannot."""
    real = score_export.parse_matches
    monkeypatch.setattr(
        score_export, "parse_matches", lambda data: real(data.replace(b",x,", b",11-5,"))
    )


def no_index(version: str) -> None:
    raise AssertionError("the package index was asked")


def in_time(address: str | None, ref: str, commit: str) -> datetime:
    """GitHub's activity log, in which every lock was published early enough."""
    return PUBLISHED


def published(
    wheel: Path, uploaded_at: datetime = BEFORE_LOCKS, *, withdrawn: bool = False
) -> Callable[[str], tuple[PublishedWheel, ...]]:
    """An index that has this wheel, whatever version is asked for."""
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    return lambda version: (PublishedWheel(digest, uploaded_at, withdrawn),)


@dataclass(frozen=True)
class ScorePlace(Place):
    """A place whose first cycle can be scored on the export in its data folder."""

    def score(self, cycle: int = 1, **options: object) -> Scored | SubmittersListed:
        """Score with the clock an hour after the export, and an index that must not be asked.

        A score with an answer about the submitters comes after the look that it needs.
        """
        self.assert_local()
        chosen = {
            "submitter_check": "nothing-found",
            "clock": FakeClock(NOW),
            "index": no_index,
            "lock_times": in_time,
            "resamples": FEW,
        } | options
        if chosen["submitter_check"] is not None:
            self._look_first(cycle, chosen)
        return run_score(self.repo, self.data, self.records, cycle, **chosen)

    def _look_first(self, cycle: int, chosen: Mapping[str, object]) -> None:
        """List the submitters of the export, unless a run did or a public result is finished."""
        scored = f"refs/tags/cycle-{cycle:02d}-score" in self.remote()
        if scored and chosen.get("deviation") is None:
            return
        listed = [run for run in self.runs(cycle).values() if run.kind != "refused"]
        digest = hashlib.sha256((self.data / "matches.csv").read_bytes()).hexdigest()
        if digest in {run.matches_sha256 for run in listed}:
            return
        # The clock of the score itself starts anew.
        look = {"submitter_check": None, "clock": copy(chosen["clock"])}
        run_score(self.repo, self.data, self.records, cycle, **dict(chosen) | look)

    def fail_locked(self, cycle: int = 1, **options: object) -> None:
        """Run the locked code so that it stops before its report, as a deviation needs first."""

        def fail(*args: object, **given: object) -> None:
            raise ValueError("the locked code cannot do this")

        with pytest.MonkeyPatch.context() as patch, pytest.raises(ValueError, match="cannot do"):
            patch.setattr("open_evaluation.score.build_cycle_data", fail)
            self.score(cycle, **options)

    def state(self) -> dict[str, object]:
        """All that a refused score must leave as it was."""
        self.assert_local()
        kept = [*(self.records / "scores").rglob("*"), *(self.records / "exports").rglob("*")]
        return {
            "remote": git(self.origin, "for-each-ref"),
            "refs": git(self.repo, "for-each-ref"),
            "HEAD": (self.repo / ".git/HEAD").read_text(),
            "status": git(self.repo, "status", "--porcelain", "--untracked-files=all"),
            "index": git(self.repo, "ls-files", "-s"),
            "records": {path: path.read_bytes() for path in kept if path.is_file()},
        }

    def remote(self) -> dict[str, str]:
        lines = git(self.origin, "for-each-ref", "--format=%(refname) %(objectname)")
        return dict(line.split(" ") for line in lines.splitlines())

    def look(self, cycle: int = 1, **options: object) -> None:
        """List the submitters, which a score of the same matches needs."""
        self.score(cycle, submitter_check=None, **options)

    def delete_exports(self) -> None:
        """Delete every kept export as a rule does, with a record of each deletion."""
        for version, names in self.store.exports().items():
            folder = f"exports/{version}"
            matches = (self.records / folder / "matches.csv").read_bytes()
            others = sorted(names - {"matches.csv"})
            files = tuple(f"{folder}/{name}" for name in (*others, "matches.csv"))
            digest, day = hashlib.sha256(matches).hexdigest(), date(2027, 9, 1)
            self.store.delete_export(Deletion(version, digest, day, at(day), "after-report", files))

    def runs(self, cycle: int = 1) -> dict[int, RunRecord]:
        return read_run_records(self.store, cycle)

    def public_record(self) -> ScoreRecord:
        text = git(self.origin, "show", f"{SCORE_TAG}:cycles/01/score.json")
        return parse_score_record(text.encode(), 1)

    def report(self, commit: str, name: str = "report.md", folder: str = "cycles/01") -> str:
        return git(self.repo, "show", f"{commit}:{folder}/{name}")

    def to_main(self) -> None:
        git(self.repo, "switch", "-q", "main")
        git(self.repo, "pull", "-q", "--ff-only", "origin", "main")

    def to_tag(self, cycle: int = 1) -> None:
        """Move the checkout to the lock of a cycle."""
        git(self.repo, "switch", "-q", "--detach", f"cycle-{cycle:02d}-lock")

    def merge_lock(self, cycle: int) -> None:
        """Merge the pull request of a lock."""
        self.to_main()
        branch = f"origin/lock/cycle-{cycle:02d}"
        git(self.repo, "fetch", "-q", "origin", "lock/*:refs/remotes/origin/lock/*")
        git(self.repo, "merge", "-q", "--no-ff", "-m", "Merge a lock", branch)
        git(self.repo, "push", "-q", "origin", "main")

    def write_export(
        self,
        rows: Sequence[Mapping[str, str]] = (*HISTORY, LATE, *WINDOW, *AFTER),
        window: tuple[date, date] = (FIRST_LOCK + timedelta(days=1), STOP),
        exported_at: datetime = DUE,
        **changes: object,
    ) -> None:
        """The two files of a scoring export, and changes to its counts."""
        data = csv_bytes(*rows)
        (self.data / "matches.csv").write_bytes(data)
        half_past_three = exported_at - timedelta(hours=8, minutes=30)
        counts = {
            "format": 1,
            "exported_at": exported_at.isoformat(),
            "matches_sha256": hashlib.sha256(data).hexdigest(),
            "withheld_sha256": None,
            "window_start": str(window[0]),
            "stopping_date": str(window[1]),
            "unconfirmed_window_matches": [
                {"state": "pending", "submitted_via": "user", "has_event": False, "chains": 3}
            ],
            "corrected_window_chains": 1,
            "disputed_window_chains": [{"state": "pending", "chains": 2}],
            "withheld_window_chains": WITHHELD,
            "expiry_runs": [
                (half_past_three - timedelta(days=1)).isoformat(),
                half_past_three.isoformat(),
            ],
            "overdue_window_matches": 0,
        }
        (self.data / "window_counts.json").write_text(json.dumps(counts | changes))


def build_scoring(
    template: Place,
    folder: Path,
    plan: Mapping[str, object] | None = None,
    wheel: Path | None = None,
    between: Mapping[str, str] | None = None,
    late_reason: str | None = None,
) -> ScorePlace:
    """Lock two cycles, the first with this cycle.json, and stand at the first one's tag.

    The files in between are merged after the first lock. With a late_reason, a count
    before the one of the second lock's day set the stopping date.
    """
    copy_place(template, folder)
    place = ScorePlace(folder)
    if plan is not None:
        files = {"plan.md": "Our plan.\n", "cycle.json": json.dumps(plan)}
        place.merge({f"cycles/01/{name}": text for name, text in files.items()})
    place.write_data(*HISTORY, CANCELLED)
    place.lock(1, candidate_wheel=wheel)
    place.merge_lock(1)
    if between is not None:
        place.merge(dict(between))
    place.write_data(*HISTORY, CANCELLED, *WINDOW)
    set_on = SECOND_LOCK if late_reason is None else SECOND_LOCK - timedelta(days=1)
    place.write_run(SECOND_LOCK, Stop(STOP, True, set_on, "a" * 12))
    place.lock(2, FakeClock(at(SECOND_LOCK)), late_reason=late_reason)
    place.merge_lock(2)
    place.write_export()
    place.to_tag()
    return place


def copy_scoring(template: ScorePlace, folder: Path) -> ScorePlace:
    copy_place(template, folder)
    # Its remote is still the template's. The next merge clones it anew.
    shutil.rmtree(folder / "other", ignore_errors=True)
    return ScorePlace(folder)


def add_third_lock(place: ScorePlace) -> None:
    """End the second cycle, lock the third, and give the export that the second is scored on."""
    place.to_main()
    place.write_data(*HISTORY, LATE, *WINDOW, *AFTER)
    place.write_run(THIRD_LOCK, Stop(SECOND_STOP, True, THIRD_LOCK, "b" * 12), cycle=2)
    place.lock(3, FakeClock(at(THIRD_LOCK)))
    # A match of the first window was cancelled, and two others were confirmed.
    late = [_doubles(92, date(2027, 3, 7), 0), _doubles(93, date(2027, 3, 8), 4)]
    place.write_export(
        (*HISTORY, LATE, *WINDOW[1:], *late, *AFTER),
        window=(SECOND_LOCK + timedelta(days=1), SECOND_STOP),
        exported_at=LATER,
    )
    place.to_tag(2)
