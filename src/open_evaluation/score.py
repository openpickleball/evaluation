# SPDX-License-Identifier: AGPL-3.0-or-later
"""Score a locked cycle once, and publish what it decides (METHOD.md sections 8, 9 and 14).

The result counts from one push of a branch and a tag. Everything before it stays
private: the commits are built without touching the checkout, and the files wait
in the folder of the run. The report follows on a local branch, because section 15
asks that a person reads it before it is pushed.
"""

import argparse
import hashlib
import logging
import re
import shlex
import tempfile
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import get_args

from open_engine import Config

from . import OpenEvalError
from .break_totals import (
    BREAKS_FILE,
    LEAST_IN_A_RECORD,
    BreakRecord,
    BreakTotals,
    add_up,
    parse_record,
    record_of,
    sealed,
)
from .candidate import release_lock
from .candidate_sections import (
    DESCRIPTIONS,
    Section,
    build_sections,
    missing,
    missing_for,
    with_lacking,
)
from .clock import Clock, utc_now
from .commits import (
    CheckoutError,
    CommitBuilder,
    check_addresses,
    check_clean,
    fetch,
    parents_of,
    remote_refs,
)
from .compared_reports import SETS_FILE, compare_with_earlier, read_sets, sets_file
from .criteria import (
    NEARLY_ALL_EVEN,
    TOO_FEW,
    TOO_FEW_BY_BOTH,
    Criterion,
    Decision,
    decide,
    not_tested,
)
from .cycle_data import CycleData, NoResult, build_cycle_data
from .cycle_report import REPORT_FILE, render
from .cycle_result import CycleResult, ShownLabelChange, SubmitterCheck
from .dataset import InputError
from .deviations import (
    Deviations,
    Ended,
    EndedBefore,
    FailedAttempt,
    OtherRun,
    RefusalCause,
    ReportedCorrection,
    RunKind,
    UnpublishedDeviation,
    find_deviations,
)
from .ended import LOCKED_LATE, EndedCycle, ended_file, finished_run, late_cycles, read_ended
from .engine_run import CANDIDATE_PREDICTIONS, predictions_csv
from .estimates import ESTIMATES_FILE, EstimatesError, parse_estimates
from .gap_comparison import GapComparison, GapSeries, compare_gap, gap_series
from .group_results import build_group_results
from .information import breaks_of, build_information
from .intervals import RESAMPLES, Interval
from .label_change import LabelChangeRecord, records_between, sets_like
from .lock import cycle_number
from .lock_correction import CorrectedLock, read_lock
from .lock_times import (
    LockTimeError,
    LockTimes,
    UncountedLockError,
    ask_github,
    published_in_time,
)
from .monitor_record import MonitorRun, counts_to_monitor, read_monitoring
from .monitoring_report import Monitoring, summarize
from .note_subjects import NoteSubject, note_subjects
from .notes import Note, read_notes
from .output import say
from .package_index import PackageIndex, ask_pypi
from .paths import GitError, PrivatePathError, checkout_top, git, private_path
from .play_checks import SUBMITTERS_FILE, build_play_checks, submitters_csv
from .publish import IdentifierError, check_no_codes, check_public_texts, check_reason
from .published_sets import Compared, MatchSets, recorded_sets
from .records import (
    RUN_FILE,
    Export,
    Records,
    RecordsError,
    open_records,
    read_scoring_export,
)
from .release import Release, same_release
from .releases import (
    ScoredCycle,
    current_release,
    read_score_records,
    shipping_release,
    unmerged_ships,
)
from .rows import Comparison, build_table, compare_candidate
from .run_record import RunRecord, first_run, read_run_records
from .score_export import (
    Earlier,
    PublicReport,
    ScoringExport,
    check_looked,
    check_same_export,
    history_changes,
    known_codes,
    own_codes,
    read_earlier,
    read_export_for,
    window_changes,
)
from .score_record import (
    FORMAT,
    SCORE_FILE,
    RatingGap,
    ScoreRecord,
    check_release,
    parse_score_record,
    score_record_bytes,
    scored_criteria,
)
from .score_sources import (
    MAIN,
    Base,
    CycleLocks,
    CycleNames,
    ScoreError,
    changes_between,
    deviation_numbers,
    differences,
    first_counting,
    previous_cycle,
    public_deviations,
    published_deviations,
    read_base,
    read_locks,
    read_public_lock,
    with_locked_moves,
)
from .source import files_at, running_package
from .terms import HASH_LIST, ForbiddenTermError, check_text, parse_hashes
from .typed_json import JsonError, encode
from .window_counts import UnreadableCountsError, WindowCounts

_log = logging.getLogger(__name__)

_REPORT = "report"  # the folder of the public files, inside the folder of a run
_LOCKED_PREDICTIONS = "predictions-locked.csv"
_FAILURE = "failure.txt"  # the kind of error that ended a locked run before its report
# These errors mean that this code cannot read an export, and not that a wrong one was given.
_UNREADABLE = (InputError, UnreadableCountsError)
_REFS = (MAIN, "refs/tags/cycle-*", "refs/heads/score/*")


@dataclass(frozen=True)
class SubmittersListed:
    """A run that only wrote the private list of matches per submitter.

    missing_notes are what the report needs a note for and has none, and to_monitor the
    dates of the counts that open-eval monitor can still do. no_estimates is why the report will
    have no comparison with the players' own estimates. is_deviation says that the look was for a
    deviation, which does not fix the export of the cycle.
    """

    cycle: int
    run: int
    path: Path
    missing_notes: tuple[NoteSubject, ...] = ()
    to_monitor: tuple[date, ...] = ()
    no_estimates: str | None = None
    is_deviation: bool = False


@dataclass(frozen=True)
class Scored:
    """A run whose report is on a local branch, at commit.

    record is the public record of a locked run, and None for a deviation. criteria are
    empty for a deviation, and for a run that an earlier one had left unfinished. tagged
    is the commit that the score tag names. compared says whether the report can be read
    side by side with the cycle's other ones. missing_notes are what the report has no reason
    for. They are not known for a run that an earlier one had left unfinished.
    """

    cycle: int
    run: int
    branch: str
    commit: str
    report: str
    folder: Path
    record: ScoreRecord | None
    tagged: str | None
    criteria: tuple[Criterion, ...] = ()
    outcome_sentence: str | None = None
    compared: Compared = Compared()
    missing_notes: tuple[NoteSubject, ...] = ()


@dataclass(frozen=True)
class _Remote:
    """What origin has at the start. main_files are those of the cycle's folder on main."""

    refs: Mapping[str, str]
    main: str
    current: Release
    main_files: Mapping[str, bytes]
    scored: Mapping[int, ScoredCycle]


@dataclass(frozen=True)
class _Kept:
    """What the private records of the cycle hold at one moment and its report depends on."""

    log: Mapping[int, RunRecord]
    other_runs: tuple[OtherRun, ...]
    # The files that the privacy warning goes by: each run that has one, and its name.
    written: frozenset[tuple[int, str]]
    notes: tuple[Note, ...]
    monitored: tuple[MonitorRun, ...]


@dataclass(frozen=True)
class _Run:
    """Everything that a run reads and checks before it computes anything.

    differs says what the run changes of what the lock fixed. reason is there for a
    deviation only. changes are the commits since the previous lock that touched the
    method or the code, and label_changes the releases since then that changed only a label.
    older_label_changes are those before that lock that no public report of an earlier cycle
    has named. estimates are the players' own. Without any, no_estimates says why.
    """

    top: Path
    store: Records
    names: CycleNames
    started_at: datetime
    remote: _Remote
    locks: CycleLocks
    base: Base
    wheel: Path | None
    reason: str | None
    differs: tuple[str, ...]
    found: ScoringExport
    counts: WindowCounts
    earlier: Earlier
    codes: frozenset[str]
    changes: tuple[str, ...]
    label_changes: tuple[LabelChangeRecord, ...]
    older_label_changes: tuple[LabelChangeRecord, ...]
    kept: _Kept
    monitoring: Monitoring
    failed_attempt: FailedAttempt | None
    resamples: int
    ended: Mapping[int, EndedCycle]
    estimates: Mapping[str, float] | None
    no_estimates: str | None

    @property
    def is_deviation(self) -> bool:
        return self.reason is not None

    @property
    def result_exists(self) -> bool:
        return self.names.score_tag in self.remote.refs

    @property
    def log(self) -> Mapping[int, RunRecord]:
        return self.kept.log

    @cached_property
    def deviations(self) -> Deviations:
        """The one place that decides them, for a look and for a score."""
        return _find_deviations(self)

    @property
    def missing_notes(self) -> tuple[NoteSubject, ...]:
        subjects = note_subjects(self.deviations, self.monitoring)
        missing = [subject for subject, text in subjects if text is None]
        for cycle, found in self.ended_monitoring.items():
            missing += [
                NoteSubject("alarm", checkpoint=look.checkpoint, cycle=cycle)
                for look in (() if found is None else found.looks)
                if look.alarm and look.finding is None
            ]
        return tuple(missing)

    @cached_property
    def all_codes(self) -> frozenset[str]:
        """Those of every run up to this cycle too, for a text that can still be changed.

        A text that nobody can change any more, and so the whole report, is checked with codes
        alone. Else a word in it would stop the cycle once an old export has it as a code. They
        are read only for such a text, because a damaged file of an old cycle stops that.
        """
        return self.codes | known_codes(self.store, self.names.cycle)

    def can_show(self, text: str, what: str) -> bool:
        """Whether a report can have this text, which is left out when the codes are not known."""
        try:
            check_reason(text, self.all_codes, self.base.hashes, what)
        except OpenEvalError:
            return False
        return True

    @cached_property
    def ended_monitoring(self) -> dict[int, Monitoring | None]:
        """The monitoring of the cycles that ended without a result and without a public report.

        A public report of a cycle's own has told of its alarms. A late lock never had a window.
        Nothing here can stop the score of this cycle.
        """
        return {
            cycle: _read_ended_monitoring(self.store, cycle, self.can_show)
            for cycle, one in self.ended.items()
            if cycle < self.names.cycle
            and not one.locked_late
            and not _public_deviations(self.top, self.remote.main, cycle)
        }


def run_score(
    repo: Path,
    data: Path,
    records: Path,
    cycle: int,
    *,
    submitter_check: SubmitterCheck | None = None,
    candidate_wheel: Path | None = None,
    deviation: str | None = None,
    clock: Clock = utc_now,
    index: PackageIndex = ask_pypi,
    lock_times: LockTimes = ask_github,
    resamples: int = RESAMPLES,
) -> Scored | SubmittersListed:
    """Score the cycle, or finish a score of it that was interrupted after its push.

    deviation is the reason for a run that is not the locked one. Without a
    submitter_check nothing is scored: the list to look at is written. A refusal leaves
    the checkout, its refs, the remote and the records as they were, but for one: when the
    locked code cannot read the export or make the report, that attempt is logged.
    """
    store = open_records(records, data)
    _check_temporary_folder()
    top = checkout_top(repo)
    _check_checkout(top)
    names = CycleNames(cycle)
    refs = remote_refs(top, *_REFS)
    if deviation is None and names.score_tag in refs:
        return _finish_earlier(top, store, names, refs)
    now = _utc(clock())
    look = submitter_check is None
    ended = _read_ended(top, refs, store)
    _check_lock_counts(top, store, names, refs, ended, lock_times)
    run = _prepare(
        top, store, names, refs, ended, now, data, candidate_wheel, deviation, look, resamples
    )
    if submitter_check is None:
        return _list_submitters(run)
    check_looked(store, cycle, run.log, run.found.export)
    if run.is_deviation:
        return _score_deviation(run, submitter_check)
    ship = _release_to_ship(run, index)
    return _score_locked(run, submitter_check, ship, clock)


def _utc(now: datetime) -> datetime:
    if now.utcoffset() is None:
        raise ScoreError("the clock gives no time zone")
    return now.astimezone(UTC)


# Before the score: what is refused.


def _check_temporary_folder() -> None:
    """A candidate's engine gets the ledger in a temporary file, so that is private data too."""
    folder = Path(tempfile.gettempdir())
    try:
        private_path(folder)
    except PrivatePathError as error:
        raise ScoreError(f"{error} Set TMPDIR to a folder outside every checkout.") from None


def _check_checkout(top: Path) -> None:
    try:
        check_clean(top)
        check_addresses(top)
    except CheckoutError as error:
        raise ScoreError(str(error)) from None


def _read_ended(top: Path, refs: Mapping[str, str], store: Records) -> dict[int, EndedCycle]:
    """The cycles that main declares ended. Without a main the run is refused later."""
    if MAIN not in refs:
        return {}
    fetch(top, MAIN)
    return read_ended(top, refs[MAIN], refs, store)


def _check_lock_counts(
    top: Path,
    store: Records,
    names: CycleNames,
    refs: Mapping[str, str],
    ended: Mapping[int, EndedCycle],
    lock_times: LockTimes,
) -> None:
    """Refuse every run of a cycle whose lock was published too late, or nobody knows when."""
    cycle = names.cycle
    if names.lock_tag not in refs:
        return  # read_locks says so
    never = f"the lock of cycle {cycle} never counts, and nothing of the cycle can be scored"
    if cycle in late_cycles(ended):
        raise ScoreError(f"{never}: {ended_file(cycle)} on main declares that it was too late")
    lock = read_public_lock(top, refs, store, read_lock(store, cycle)).original
    try:
        published_in_time(top, cycle, refs[names.lock_tag], lock.lock_date, lock_times)
    except LockTimeError as error:
        raise ScoreError(
            f"nothing shows that the lock of cycle {cycle} was published in time, and it does not "
            f"count until GitHub does (METHOD.md, section 8). {error}"
        ) from error
    except UncountedLockError as error:
        raise ScoreError(
            f"{never}: {error}. Declare the cycle ended with {ended_file(cycle)} and the reason "
            f'"{LOCKED_LATE}" (cycles/README.md)'
        ) from error


def _prepare(
    top: Path,
    store: Records,
    names: CycleNames,
    refs: Mapping[str, str],
    ended: Mapping[int, EndedCycle],
    now: datetime,
    data: Path,
    wheel: Path | None,
    reason: str | None,
    look: bool,
    resamples: int,
) -> _Run:
    """Read all that the run needs. Nothing here writes, but for the log of a failed attempt."""
    if reason is not None and not (reason.strip() and _can_be_written(reason)):
        raise ScoreError("--deviation needs the reason for the run, as plain text")
    if reason is None and names.cycle in ended:
        raise ScoreError(
            f"{ended_file(names.cycle)} on main declares that cycle {names.cycle} ended without a "
            "result, so it gets none any more. Only a deviation can still report on it"
        )
    late = late_cycles(ended)
    locks = read_locks(top, refs, store, names.cycle, late)
    if now < locks.export_due:
        raise ScoreError(
            f"cycle {names.cycle} can be scored from {locks.export_due:%Y-%m-%d %H:%M} UTC on, "
            f"and it is now {now:%Y-%m-%d %H:%M} UTC"
        )
    remote = _read_remote(top, names, refs)
    base = read_base(top, names, wheel)
    base = with_locked_moves(top, names, base, locks)
    differs = differences(base, locks.lock)
    record_is_wrong = _record_is_wrong(locks, base, differs)
    if reason is None:
        _check_no_result_waits(top, store, remote, names.cycle)
        _check_locked_run(top, names, remote, locks, base, differs, ended)
    elif not differs and names.score_tag not in refs and names.cycle not in ended:
        if record_is_wrong:
            raise ScoreError(
                f"nothing differs from the lock of cycle {names.cycle} but the commit that its "
                f"record names. {_correct_first(names)}"
            )
        raise ScoreError(
            f"nothing differs from the lock of cycle {names.cycle}, and it has no locked result "
            f"yet, so this would be a look at that result. Check out the tag "
            f"cycle-{names.label}-lock and run score without --deviation"
        )
    if differs:
        differs = (*differs, f"The commit that ran is {base.commit}")
    kept = _read_kept(store, names.cycle)
    log = kept.log
    monitoring = summarize(counts_to_monitor(store, names.cycle), kept.monitored, kept.notes)
    if not look:
        _check_findings(top, store, names.cycle, monitoring)
    export = read_scoring_export(data)
    if reason is None:
        check_same_export(store, log, export)
    try:
        found, counts = read_export_for(export, locks, now)
    except _UNREADABLE:
        if reason is None:
            _log_refusal(store, names, base, export, now, log, "unreadable-export")
        raise
    estimates, no_estimates = _read_estimates(found, is_deviation=reason is not None)
    if reason is None:
        if parts := with_lacking(base.plan, missing(base.plan.rule)):
            _log_refusal(store, names, base, export, now, log, "missing-parts")
            raise ScoreError(_missing_parts(names.cycle, parts))
        if not look:
            _check_same_resamples(log, resamples)
    elif not look:
        changed = _other_export(names, remote, log, found)
        differs = differs if changed is None else (*differs, changed)
    attempt = _failed_attempt(store, names, log, locks.commit, export)
    public = _public_reports(top, remote, names.cycle, late)
    earlier = read_earlier(
        store,
        names.cycle,
        None,
        late,
        first_counting(names.cycle, late),
        public,
        counts.exported_at,
    )
    run = _Run(
        top=top,
        store=store,
        names=names,
        started_at=now,
        remote=remote,
        locks=locks,
        base=base,
        wheel=wheel,
        reason=reason,
        differs=differs,
        found=found,
        counts=counts,
        earlier=earlier,
        codes=found.codes | earlier.codes,
        changes=changes_between(top, locks),
        label_changes=records_between(top, locks.previous_taken_from, locks.taken_from),
        older_label_changes=_unnamed_label_changes(top, refs, locks, public),
        kept=kept,
        monitoring=monitoring,
        failed_attempt=attempt,
        resamples=resamples,
        ended=ended,
        estimates=estimates,
        no_estimates=no_estimates,
    )
    _check_outside_texts(run)
    # After a declaration no result can come, so a deviation cannot come before it.
    waits = not run.result_exists and names.cycle not in ended
    if run.is_deviation and attempt is None and waits:
        if record_is_wrong:
            raise ScoreError(
                f"cycle {names.cycle} has no locked result, so it gets no deviation yet. "
                f"{_correct_first(names)}"
            )
        raise ScoreError(
            f"cycle {names.cycle} has no locked result, and the private log has no run of the "
            "locked code that failed on this export with a known cause. METHOD.md, section 14, "
            "allows a deviation before the result only then. Check out the tag "
            f"cycle-{names.label}-lock and run score on this export without --deviation. A run "
            "that was stopped does not count, so run it again"
        )
    if run.is_deviation and not run.result_exists:
        _check_no_other_export(store, names, log, locks.commit, export, names.cycle in ended)
    return run


def _read_estimates(
    found: ScoringExport, *, is_deviation: bool
) -> tuple[Mapping[str, float] | None, str | None]:
    """The players' own estimates in the export, or None and why.

    A file that breaks a rule stops a run for the cycle's result before anything is logged, so
    that another one can still take its place. A deviation can be bound to an export that nobody
    can change any more, so it goes on without them.
    """
    if found.export.estimates is None:
        return None, f"The export has no {ESTIMATES_FILE}"
    players = {player for one in found.records for player in (*one.match.team_a, *one.match.team_b)}
    try:
        return parse_estimates(found.export.estimates, players), None
    except EstimatesError as error:
        if is_deviation:
            return None, error.problem
        raise


def _read_kept(store: Records, cycle: int, leave_out: int | None = None) -> _Kept:
    """Read the records of the cycle, without the run that asks."""
    log = read_run_records(store, cycle)
    if leave_out is not None:
        del log[leave_out]
    others = tuple(
        OtherRun(number, run.started_at, run.kind, run.reason, _ended(store, cycle, number, run))
        for number, run in log.items()
    )
    written = frozenset(
        (number, name)
        for number in log
        for name in (f"{_REPORT}/{REPORT_FILE}", SETS_FILE)
        if (store.run_folder(cycle, number) / name).exists()
    )
    return _Kept(log, others, written, read_notes(store, cycle), read_monitoring(store, cycle))


def _ended(store: Records, cycle: int, number: int, run: RunRecord) -> Ended | None:
    """How a locked run ended, when that is not with a report alone."""
    if run.kind != "locked":
        return None
    error = _recorded_error(store, cycle, number)
    return None if error is None and _has_report(store, cycle, number) else Ended(error)


def _has_report(store: Records, cycle: int, number: int) -> bool:
    return (store.run_folder(cycle, number) / _REPORT / REPORT_FILE).exists()


def _recorded_error(store: Records, cycle: int, number: int) -> str | None:
    """The kind of the error that ended a run. It goes into a report, so it must be a name."""
    path = store.run_folder(cycle, number) / _FAILURE
    if not path.is_file():
        return None
    kind = path.read_bytes().decode(errors="replace")
    if not (kind.isascii() and kind.isidentifier()):
        raise ScoreError(
            f"{path} has to hold the kind of the error that ended run {number} of cycle {cycle}, "
            "such as ValueError, and nothing else. When nobody knows the cause, remove the file "
            "by hand"
        )
    return kind


def _check_findings(top: Path, store: Records, cycle: int, monitoring: Monitoring) -> None:
    """Refuse a report that could not say what the investigation of an alarm found."""
    for look in monitoring.looks:
        if look.alarm and look.finding is None:
            subject = NoteSubject("alarm", checkpoint=look.checkpoint)
            raise ScoreError(
                f"{subject.words} of cycle {cycle} went off, and no finding is recorded. The "
                "report has to say what the investigation found (METHOD.md, section 12), so "
                "nothing was scored. Record it, then run score again: "
                f"{subject.command(top, store.root, cycle)}"
            )


def _read_ended_monitoring(
    store: Records, cycle: int, can_show: Callable[[str, str], bool]
) -> Monitoring | None:
    """What may be public of the monitoring of a cycle that ended, or None without its records.

    A finding that a rule or a code of today forbids is left out, as the reason of a correction
    is. The report then says so in its place.
    """
    try:
        counts, monitored = counts_to_monitor(store, cycle), read_monitoring(store, cycle)
    except (RecordsError, JsonError):
        return None
    if not counts:
        # Each locked cycle has counts, so these were lost.
        return None
    try:
        notes, told = read_notes(store, cycle), None
    except (RecordsError, JsonError):
        notes, told = (), "nobody can tell from here, because the notes on it cannot be read"
    found = summarize(counts, monitored, notes)
    looks = [
        replace(look, finding=told or _finding_to_show(look.finding, can_show))
        if look.alarm
        else look
        for look in found.looks
    ]
    return replace(found, looks=tuple(looks))


def _finding_to_show(text: str | None, can_show: Callable[[str, str], bool]) -> str | None:
    if text is None or can_show(text, "the finding on an alarm"):
        return text
    return "a text is recorded that this report cannot show"


def _check_same_resamples(log: Mapping[int, RunRecord], resamples: int) -> None:
    """Refuse a repeat of the locked run that could give other intervals than the first one."""
    for number, one in log.items():
        if one.kind == "locked" and one.resamples != resamples:
            raise ScoreError(
                f"run {number} of this cycle was a locked run with {one.resamples} resamples, and "
                f"this one has {resamples}. A repeat has to be the same run"
            )


def _can_be_written(text: str) -> bool:
    """Whether a file can hold the text: it has no NUL and no half of a surrogate pair."""
    return not re.search("[\0\ud800-\udfff]", text)


def _read_remote(top: Path, names: CycleNames, refs: Mapping[str, str]) -> _Remote:
    """What origin says about main and about every scored cycle."""
    if MAIN not in refs:
        raise ScoreError("the remote origin has no branch main")
    fetch(top, MAIN)
    main = refs[MAIN]
    scored = read_score_records(top, refs)
    waiting = unmerged_ships(top, main, scored)
    if waiting:
        raise ScoreError(
            f"the ship that cycle {waiting[0]} decided is not merged. Move the pin and "
            "release.json to it by a pull request first, because no window is scored before"
        )
    return _Remote(
        refs, main, current_release(top, main), files_at(top, main, names.folder), scored
    )


def _check_locked_run(
    top: Path,
    names: CycleNames,
    remote: _Remote,
    locks: CycleLocks,
    base: Base,
    differs: tuple[str, ...],
    ended: Mapping[int, EndedCycle],
) -> None:
    """Refuse a run that is not on exactly what the lock fixed, or that comes too early."""
    cycle, tag = names.cycle, f"cycle-{names.label}-lock"
    found = list(differs)
    if base.commit != locks.commit:
        found.insert(0, f"the checkout is at {base.commit}, and the tag {tag} is at {locks.commit}")
    # A fault of the record alone, which no run can change. So a deviation does not name it.
    if locks.lock.commit != locks.taken_from:
        found.append(
            f"the lock record names the commit {locks.lock.commit}, and the lock was taken from "
            f"{locks.taken_from}"
        )
    if found:
        raise ScoreError(
            f"this is not what the lock of cycle {cycle} fixed: {'; '.join(found)}. For the "
            f"cycle's result, check out the tag {tag}. Any other run needs --deviation. A lock "
            "record that was wrong from the start is corrected with open-eval relock"
        )
    branch = names.branch.removeprefix("refs/heads/")
    if names.branch in remote.refs or git(top, "for-each-ref", names.branch):
        raise ScoreError(
            f"there is a branch {branch} on origin or in {top}, and cycle {cycle} has no result. "
            "See what is on it, then delete it"
        )
    for name in (SCORE_FILE, REPORT_FILE):
        if f"{names.folder}/{name}" in remote.main_files:
            raise ScoreError(f"main already has {names.folder}/{name}, and origin has no score tag")
    # Also behind cycles that were declared ended, because each result has to be published.
    previous = previous_cycle(cycle, ended)
    if not (
        previous is None
        or previous in remote.scored
        or _public_deviations(top, remote.main, previous)
    ):
        raise ScoreError(
            f"cycle {previous} has no result on origin and no deviation report on main. "
            "Score it first"
        )
    check_release("locked_release", base.engine.release)


def _check_no_result_waits(top: Path, store: Records, remote: _Remote, cycle: int) -> None:
    """Refuse while an earlier cycle has a result on this machine that is not published.

    Each one counts, however old it is and whatever is on main for it. Somebody can have seen
    that result, so it must never be passed by.
    """
    for earlier in range(1, cycle):
        if earlier in remote.scored or (run := finished_run(store, earlier)) is None:
            continue
        name = ended_file(earlier)
        declared = bool(files_at(top, remote.main, name))
        beside = f" {name} on main does not count beside it." if declared else ""
        raise ScoreError(
            f"run {run} on what the lock of cycle {earlier} fixed has made its report, and that "
            f"result is not public.{beside} Score cycle {earlier} again, which publishes it. Do "
            "that before its export is 18 months old, and at least a week before that day, "
            "because delete-exports can take it from then on. Without the export, and without a "
            "change to the method, no later cycle can be scored"
        )


def _record_is_wrong(locks: CycleLocks, base: Base, differs: tuple[str, ...]) -> bool:
    """Whether the lock record itself is at fault, as far as this checkout can show it."""
    return locks.lock.commit != locks.taken_from or (base.commit == locks.commit and bool(differs))


def _correct_first(names: CycleNames) -> str:
    return (
        f"The lock record is wrong. Correct it with open-eval relock at the tag "
        f"cycle-{names.label}-lock, and then run score there without --deviation"
    )


def _missing_parts(cycle: int, parts: Sequence[str]) -> str:
    listed = "; ".join(DESCRIPTIONS[part] for part in parts)
    return (
        f"the locked code cannot make these parts of the report of cycle {cycle}: {listed}. "
        "So it has no locked run. A deviation on newer code can report on it"
    )


def _check_no_other_export(
    store: Records,
    names: CycleNames,
    log: Mapping[int, RunRecord],
    locked: str,
    export: Export,
    ended: bool,
) -> None:
    """Refuse a deviation whose numbers would show what comes of another export than the result's.

    Once the locked code has read an export, the result can only come from that one. After a
    declaration there is none, and nobody can choose the export of the evidence either.
    """
    why = (
        "was declared ended without a result. A deviation of it runs on that export only"
        if ended
        else "has no locked result. That export gives the result, so before it no deviation runs "
        "on this one"
    )
    for number, run in log.items():
        read = run.kind in ("submitters", "locked") and not run.is_deviation_look
        if read and run.commit == locked and not run.is_of(export):
            gone = store.deleted(run.data_version)
            differ = _beside_the_matches(run, export)
            other = (
                f"The other export has the data version {run.data_version}"
                if differ is None
                else f"The other export has the same matches. {differ}"
            )
            raise ScoreError(
                f"run {number} of the locked code read another export, and cycle {names.cycle} "
                f"{why}. {other}{'' if gone is None else f'. But {gone}'}"
            )


def _beside_the_matches(run: RunRecord, export: Export) -> str | None:
    """What differs between two exports with the same matches, or None when the matches do."""
    if run.matches_sha256 != export.matches_sha256:
        return None
    pairs = {
        "counts": (run.counts_sha256, export.counts_sha256),
        "estimates": (run.estimates_sha256, export.estimates_sha256),
    }
    differ = [name for name, (theirs, ours) in pairs.items() if theirs != ours]
    return f"The {' and the '.join(differ)} differ"


def _failed_attempt(
    store: Records,
    names: CycleNames,
    log: Mapping[int, RunRecord],
    locked: str,
    export: Export,
) -> FailedAttempt | None:
    """The last run of the locked code that failed on this export, with what stopped it.

    There is none when any of its runs wrote a report: one that was not pushed can be
    repeated, so what the lock fixed works. Nor does a run count that left no error,
    because somebody stopped it or the system did.
    """
    found = None
    for number, run in log.items():
        if run.commit != locked or run.kind not in ("locked", "refused"):
            continue
        if _has_report(store, names.cycle, number):
            return None
        cause = run.refusal or _recorded_error(store, names.cycle, number)
        if cause and run.is_of(export):
            refused = run.refusal is not None
            found = FailedAttempt(number, run.started_at, run.data_version, cause, refused)
    return found


def _log_refusal(
    store: Records,
    names: CycleNames,
    base: Base,
    export: Export,
    now: datetime,
    log: Mapping[int, RunRecord],
    cause: RefusalCause,
) -> None:
    """Log that the locked code cannot do this run. The cause is a fixed word and holds no code."""
    record = _record(base, export, now, kind="refused", refusal=cause)
    store.keep_export(export)
    store.add_run(names.cycle, encode(record), expected=max(log, default=0) + 1)


def _public_deviations(top: Path, main: str, cycle: int) -> frozenset[int]:
    """The numbers of the deviations of this cycle whose report is on main."""
    names = CycleNames(cycle)
    return public_deviations(files_at(top, main, names.folder), names)


def _public_reports(
    top: Path, remote: _Remote, cycle: int, late: Collection[int]
) -> dict[int, PublicReport]:
    """The public reports of the cycles before this one: a result, or else deviations on main."""
    reports = {}
    for one in range(1, cycle):
        if one in late:
            continue
        if one in remote.scored:
            reports[one] = PublicReport(remote.scored[one].record)
        elif public := _public_deviations(top, remote.main, one):
            reports[one] = PublicReport(None, public)
    return reports


def _unnamed_label_changes(
    top: Path, refs: Mapping[str, str], locks: CycleLocks, public: Collection[int]
) -> tuple[LabelChangeRecord, ...]:
    """Those before the previous lock that no public report of an earlier cycle has named.

    A cycle can end without a report. So they are those since the lock of the last earlier cycle
    that has one, or all of them. Its tag gives that lock, because this machine can have lost the
    record of an old one.
    """
    last = max(public, default=None)
    if locks.previous is None or last == locks.previous.cycle:
        return ()
    before = None
    if last is not None:
        tag = CycleNames(last).lock_tag
        fetch(top, tag)
        before = parents_of(top, refs[tag])[0]
    return records_between(top, before, locks.previous_taken_from)


def _other_export(
    names: CycleNames, remote: _Remote, log: Mapping[int, RunRecord], found: ScoringExport
) -> str | None:
    """What to say when a deviation reads another export than the cycle's result or first run."""
    export = found.export
    result, first = remote.scored.get(names.cycle), first_run(log)
    differ = None
    if result is not None and result.record.matches_sha256 != export.matches_sha256:
        other, version = "result", result.record.data_version
    elif first is not None and not first[1].is_of(export):
        other, version = "first run", first[1].data_version
        differ = _beside_the_matches(first[1], export)
    else:
        return None
    text = (
        f"The export is another one than that of the cycle's {other}: its data version is "
        f"{export.data_version}, and that one's is {version}"
    )
    return text if differ is None else f"{text}. {differ}"


def _check_outside_texts(run: _Run) -> None:
    """Refuse a text from a person that the report could not show, before anything is computed."""
    hashes = run.base.hashes
    if run.reason is not None:
        # The report of the locked run shows this reason too, and that run has the lock's list.
        listed = files_at(run.top, run.locks.commit, HASH_LIST.as_posix())
        hashes |= parse_hashes(listed.get(HASH_LIST.as_posix(), b""), HASH_LIST.as_posix())
        check_reason(run.reason, run.all_codes, hashes, "the reason of this run")
    reasons = {
        "the reason of the late lock": run.locks.lock.late_reason,
        **{f"the reason of run {number}": one.reason for number, one in run.log.items()},
    }
    for where, text in reasons.items():
        if text is not None:
            check_reason(text, run.codes, run.base.hashes, where)
    for subject, text in note_subjects(run.deviations, run.monitoring):
        if text is None:
            continue
        try:
            check_reason(text, run.codes, run.base.hashes, f"the note on {subject.words}")
        except (IdentifierError, ForbiddenTermError) as error:
            command = subject.command(run.top, run.store.root, run.names.cycle)
            raise type(error)(
                f"{error}. A later note on the same thing counts instead of it: {command}"
            ) from None
    # This one is public and fixed, so words that only look like a code must not stop the cycle.
    if run.base.plan.reason is not None:
        check_no_codes(run.base.plan.reason, run.codes, "the reason in the plan")
        check_text(run.base.plan.reason, "the reason in the plan", run.base.hashes)
    for where, text in (run.base.plan.move_names | run.base.plan.move_texts).items():
        check_no_codes(text, run.codes, where)
        check_text(text, where, run.base.hashes)


def _release_to_ship(run: _Run, index: PackageIndex) -> Release | None:
    """The release that the candidate would ship. PyPI is asked now, before any score."""
    ship = shipping_release(run.base.plan.candidate, run.locks.lock, index)
    if ship is not None:
        check_release("ship", ship)
    return ship


# The run.


def _record(
    base: Base, export: Export, now: datetime, kind: RunKind, **fields: object
) -> RunRecord:
    """The record of a run of this package on this export."""
    record = RunRecord(
        kind=kind,
        started_at=now,
        reason=None,
        deviation_number=None,
        commit=base.commit,
        package_version=base.package.version,
        package_sha256=base.package.sha256,
        data_version=export.data_version,
        matches_sha256=export.matches_sha256,
        counts_sha256=export.counts_sha256 or "",
        estimates_sha256=export.estimates_sha256,
        submitter_check=None,
        resamples=None,
    )
    return replace(record, **fields)


def _start(run: _Run, kind: RunKind, submitter_check: SubmitterCheck | None) -> tuple[int, int]:
    """Log the run before it computes anything. Gives its number, and that of its deviation."""
    if read_run_records(run.store, run.names.cycle) != run.log:
        raise ScoreError(
            f"another run of cycle {run.names.cycle} was logged while this one was checked. "
            "Run score again"
        )
    export = run.found.export
    deviation = None
    if kind == "deviation":
        used = deviation_numbers(run.top, run.remote.refs, run.remote.main_files, run.names)
        used |= {one.deviation_number for one in run.log.values() if one.deviation_number}
        deviation = max(used, default=0) + 1
    record = _record(
        run.base,
        export,
        run.started_at,
        kind,
        reason=run.reason,
        deviation_number=deviation,
        submitter_check=submitter_check,
        resamples=None if kind == "submitters" else run.resamples,
    )
    # A reason that no file can hold is refused here, with nothing kept yet.
    data = encode(record)
    run.store.keep_export(export)
    # The report lists the runs of the log, and this record has a number that they left free.
    number = run.store.add_run(run.names.cycle, data, expected=max(run.log, default=0) + 1)
    window = [
        one
        for one in run.found.records
        if run.locks.lock.window_start <= one.match.played_on <= run.locks.stopped.played_on
    ]
    run.store.write_run_file(run.names.cycle, number, SUBMITTERS_FILE, submitters_csv(window))
    return number, deviation


def _list_submitters(run: _Run) -> SubmittersListed:
    number, _ = _start(run, "submitters", None)
    folder = run.store.run_folder(run.names.cycle, number)
    return SubmittersListed(
        cycle=run.names.cycle,
        run=number,
        path=folder / SUBMITTERS_FILE,
        missing_notes=run.missing_notes,
        to_monitor=_to_monitor(run),
        no_estimates=run.no_estimates,
        is_deviation=run.is_deviation,
    )


def _to_monitor(run: _Run) -> tuple[date, ...]:
    """The counts that monitor would do now. It leaves a cycle alone once a report is written."""
    cycle = run.names.cycle
    if any(_has_report(run.store, cycle, number) for number in run.log):
        return ()
    return _not_monitored(run.store, cycle, run.kept.monitored)


def _not_monitored(
    store: Records, cycle: int, monitored: tuple[MonitorRun, ...]
) -> tuple[date, ...]:
    return tuple(count.run_date for count in counts_to_monitor(store, cycle)[len(monitored) :])


def _find_deviations(run: _Run) -> Deviations:
    locks, scored = run.locks, run.remote.scored
    changes = history_changes(run.earlier, run.found.records, locks.lock.lock_date)
    windows = window_changes(run.earlier, run.found, locks, scored)
    added, removed = (None, None) if changes is None else changes
    deleted = run.earlier.history_deleted
    return find_deviations(
        lock=locks.lock,
        counts=run.counts,
        export_due=locks.export_due,
        missed_mondays=locks.missed_mondays,
        history_added=added,
        history_removed=removed,
        history_deleted=None if deleted is None else deleted.rule,
        previous_window=windows.previous,
        other_runs=run.kept.other_runs,
        older_windows=windows.older,
        previous_unreadable=run.earlier.previous is not None and run.earlier.previous.unreadable,
        windows_left_out=locks.windows_left_out,
        windows_not_compared=windows.not_compared,
        corrections=[_reported_correction(run, step) for step in locks.corrections],
        unread_corrections=locks.unread_corrections,
        # By cycle and once each, without the tags, which nobody can find.
        untagged_corrections=sorted({one.cycle for one in locks.untagged_corrections}),
        notes=run.kept.notes,
        made_later=windows.made_later,
        unpublished=_unpublished(run),
        ended_before=[
            _reported_end(run, one)
            for number, one in run.ended.items()
            if number <= locks.lock.cycle
        ],
    )


def _unpublished(run: _Run) -> Iterator[UnpublishedDeviation]:
    """The deviations of earlier cycles that made their report, which main does not have.

    Somebody can have seen what each of them said, so a later report names it.
    """
    for cycle in range(1, run.names.cycle):
        public = _public_deviations(run.top, run.remote.main, cycle)
        for number, one in read_run_records(run.store, cycle).items():
            if one.kind == "deviation" and one.deviation_number not in public:
                if _has_report(run.store, cycle, number):
                    yield UnpublishedDeviation(cycle, one.deviation_number, number, one.started_at)


def _reported_end(run: _Run, one: EndedCycle) -> EndedBefore:
    """A declaration as the report can show it. Its text is handled as that of a correction."""
    shown = run.can_show(one.reason, "the reason of a declaration")
    return EndedBefore(one.cycle, one.reason if shown else None)


def _shown_label_changes(run: _Run) -> Iterator[ShownLabelChange]:
    """The label changes that this report names, the oldest first."""
    for one in run.older_label_changes:
        yield _shown_label_change(run, one, before_previous=True)
    for one in run.label_changes:
        yield _shown_label_change(run, one, before_previous=False)


def _shown_label_change(
    run: _Run, one: LabelChangeRecord, *, before_previous: bool
) -> ShownLabelChange:
    """A label change as the report can show it. Its text is handled as that of a correction."""
    shown = run.can_show(one.reason, "the reason of a label change")
    return ShownLabelChange(
        number=one.number,
        release=one.release,
        replaces=one.replaces,
        reason=one.reason if shown else None,
        before_previous=before_previous,
    )


def _reported_correction(run: _Run, step: CorrectedLock) -> ReportedCorrection:
    """A correction as the report can show it.

    Its reason is public and fixed. So one that a later hash list or export forbids is left
    out, and never stops the score.
    """
    correction = step.correction
    shown = run.can_show(correction.reason, "the reason of a correction")
    return ReportedCorrection(
        cycle=correction.cycle,
        number=correction.number,
        corrected_at=correction.corrected_at,
        changed=step.changed,
        first_score=correction.first_score,
        reason=correction.reason if shown else None,
    )


def _compute(
    run: _Run,
    submitter_check: SubmitterCheck,
    *,
    deviation: int | None = None,
    ship: Release | None = None,
) -> tuple[CycleResult, MatchSets]:
    """Everything that the report says, and the matches behind it. A deviation has no decision.

    In a cycle without a result none is computed, so that nothing can publish one.
    """
    resamples = run.resamples
    lock, plan, release = run.locks.lock, run.base.plan, run.base.engine.release
    data = build_cycle_data(
        run.found.records,
        lock_date=lock.lock_date,
        stop=run.locks.stopped.played_on,
        cfg=Config.published(release.parameter_set),
        plan=plan,
        wheel=run.wheel,
        locked_version=lock.locked_release.version,
        runs_instead=release if release_lock(run.base.engine) != lock.locked_release else None,
    )
    gap = GapComparison(why_none="no_result")
    with recorded_sets() as sets:
        table = information = comparison = None
        sections: tuple[Section, ...] = ()
        # It is empty in a cycle without a result.
        groups = build_group_results(data, resamples)
        if data.no_result is None:
            table = build_table(data, resamples)
            comparison = None if plan.candidate is None else compare_candidate(data, resamples)
            sections = build_sections(data)
            information = build_information(data, table, resamples)
            gap = _compare_gap(run, data)
            checks = build_play_checks(data, run.counts)
    if data.no_result is not None:
        # The report shows only its counts of chains, so no set of matches is named.
        checks = build_play_checks(data, run.counts)
    label_changes = records_between(run.top, None, run.base.commit)
    result = CycleResult(
        kind="locked" if deviation is None else "deviation",
        deviation_number=deviation,
        deviation_reason=run.reason,
        differences=run.differs,
        locked_result_exists=run.result_exists,
        lock=lock,
        previous_lock=run.locks.previous,
        changes=run.changes,
        release=release,
        data=data,
        table=table,
        comparison=None if comparison is None else comparison.shown(),
        decision=None if run.is_deviation else _decide(run, data, comparison, sections, ship),
        sections=sections,
        missing=() if data.no_result is not None else missing_for(plan, tested=not data.untested),
        information=information,
        checks=checks,
        submitter_check=submitter_check,
        stopped=run.locks.stopped,
        export_due=run.locks.export_due,
        deviations=run.deviations,
        run_date=run.started_at.date(),
        previous_corrected=run.locks.previous_corrected,
        compared=_compare_reports(run, sets, gap.sets),
        failed_attempt=run.failed_attempt,
        monitoring=run.monitoring,
        ended_monitoring=run.ended_monitoring,
        break_totals=_break_totals(run, data) if _adds_to_totals(run, data) else None,
        label_changes=tuple(_shown_label_changes(run)),
        like_v1=sets_like("v1", label_changes),
        like_v2=sets_like("v2", label_changes),
        groups=groups,
        gap=gap,
        gap_series=None if run.is_deviation else _gap_series(run, gap),
    )
    return result, sets


# The comparison with the players' own estimates. It only informs too.


def _compare_gap(run: _Run, data: CycleData) -> GapComparison:
    if run.estimates is None:
        missing = run.found.export.estimates is None
        return GapComparison(why_none="no_file" if missing else "unreadable")
    try:
        # Apart, because another report of the cycle can lack these shares and no more.
        with recorded_sets() as sets:
            found = compare_gap(data, run.estimates)
        return replace(found, sets=frozenset(sets))
    except Exception as error:  # noqa: BLE001  (whatever it is, the result is worth more)
        # Its message can quote a code.
        kind = type(error).__name__
        _log.warning("The comparison with the players' own estimates failed: %s", kind)
        return GapComparison(why_none="failed")


def _gap_series(run: _Run, gap: GapComparison) -> GapSeries:
    """Which official reports in a row reopen the decision, this one included."""
    results = {cycle: scored.record.rating_gap for cycle, scored in run.remote.scored.items()}
    return gap_series(results | {run.names.cycle: _gap_word(gap)}, run.ended)


def _gap_word(gap: GapComparison) -> RatingGap | None:
    """The result of the comparison as score.json has it."""
    return None if gap.reading is None else gap.reading.outcome.value


# The running totals by longest break. They only inform, so no error in them ends a locked run.


def _adds_to_totals(run: _Run, data: CycleData) -> bool:
    return not run.is_deviation and data.no_result is None


def _own_breaks(run: _Run, data: CycleData) -> BreakRecord:
    return record_of(data, breaks_of(data), run.names.cycle, run.base.engine.release)


def _break_totals(run: _Run, data: CycleData) -> BreakTotals | None:
    """The totals of this report, or None when they could not be worked out."""
    try:
        records, unread = _published_breaks(run)
        unpublished, unknown = _finished_elsewhere(run)
        if unread or unknown or unpublished:
            return BreakTotals(unread=tuple(sorted(unread | unknown)), unpublished=unpublished)
        return add_up(records, _own_breaks(run, data))
    except Exception as error:  # noqa: BLE001  (whatever it is, the result is worth more)
        _log_no_totals(error)
        return None


def _published_breaks(run: _Run) -> tuple[list[BreakRecord], set[int]]:
    """The records of every other cycle with a result, and the cycles without a sound one."""
    found, unread = [], set()
    for cycle, scored in sorted(run.remote.scored.items()):
        if cycle == run.names.cycle:
            continue
        # Such a cycle has no result, and nothing to add.
        if scored.record.nearly_all_even or scored.record.scored_matches < LEAST_IN_A_RECORD:
            continue
        try:
            public = find_public_run(run.top, run.store, CycleNames(cycle), scored.commit)
            if public is None:
                unread.add(cycle)
                continue
            data = run.store.run_file(cycle, public[0], BREAKS_FILE)
            found.append(parse_record(data, scored.record, public[0]))
        except (OpenEvalError, OSError):
            unread.add(cycle)
    return found, unread


def _finished_elsewhere(run: _Run) -> tuple[tuple[int, ...], set[int]]:
    """The other cycles with a finished run whose result is not public, and those it cannot tell of.

    Somebody can have read the totals in such a report, and this one does not have its cycle.
    """
    found, unknown = [], set()
    for cycle in run.store.cycles():
        if cycle == run.names.cycle or cycle in run.remote.scored:
            continue
        try:
            if finished_run(run.store, cycle) is not None:
                found.append(cycle)
        except (OpenEvalError, OSError):
            unknown.add(cycle)
    return tuple(found), unknown


def _keep_breaks(
    run: _Run, number: int, result: CycleResult
) -> tuple[CycleResult, dict[str, bytes]]:
    """The private record for the other cycles, and the result that can go with it.

    Without a record nobody knows later what joined a total here, so the report then has none.
    """
    found = result.break_totals
    try:
        record = sealed(
            _own_breaks(run, result.data), number, () if found is None else found.batches
        )
        return result, {BREAKS_FILE: encode(record)}
    except Exception as error:  # noqa: BLE001  (as above)
        _log_no_totals(error)
        has_totals = found is not None and found.groups
        return replace(result, break_totals=None) if has_totals else result, {}


def _log_no_totals(error: Exception) -> None:
    # Its message can quote a code.
    _log.warning("The totals by longest break failed: %s", type(error).__name__)


def _compare_reports(run: _Run, sets: MatchSets, gap_sets: MatchSets) -> Compared:
    """Compare with every other report of the cycle. One of another machine cannot be."""
    names, refs = run.names, run.remote.refs
    found = compare_with_earlier(
        run.store, names.cycle, run.log, sets, f"{_REPORT}/{REPORT_FILE}", gap_sets
    )
    elsewhere = any(
        not _is_own_deviation(run, number, files)
        for number, files in published_deviations(run.top, refs, run.remote.main_files, names)
    )
    result = run.remote.scored.get(names.cycle)
    if result is not None:
        elsewhere |= find_public_run(run.top, run.store, names, result.commit) is None
    return replace(found, unknown=found.unknown or elsewhere)


def _is_own_deviation(run: _Run, number: int, public: Mapping[str, bytes]) -> bool:
    """Whether a published deviation is a report of this machine's log.

    Its number alone does not show that. The words of the report can change before it is
    published, and its numbers cannot. A report without a result has no numbers, and
    its number then is all that there is to go by.
    """
    numbers = {name: data for name, data in public.items() if name.endswith(".csv")}
    folders = (
        run.store.run_folder(run.names.cycle, logged) / _REPORT
        for logged, one in run.log.items()
        if one.deviation_number == number
    )
    return any(
        (folder / REPORT_FILE).exists()
        and {path.name: path.read_bytes() for path in folder.glob("*.csv")} == numbers
        for folder in folders
    )


def _deciding_intervals(comparison: Comparison | None) -> tuple[Interval | None, Interval | None]:
    """The two-way intervals of the Brier score and log loss, which alone decide.

    They are private: the matches can be on too few dates to show them. This needs the comparison
    as compare_candidate gives it, because the one of a report has none of them.
    """
    if comparison is None:
        return None, None
    return comparison.deciding["brier"], comparison.deciding["log_loss"]


def _shown_intervals(comparison: Comparison | None) -> tuple[Interval | None, Interval | None]:
    """The same two as the report has them, for the public record."""
    if comparison is None:
        return None, None
    return comparison.differences["brier"].two_way, comparison.differences["log_loss"].two_way


def _numbers_withheld(result: CycleResult) -> bool:
    """Whether the criteria were decided on numbers that the report does not give."""
    comparison = result.comparison
    if comparison is None or result.decision is None or not result.decision.criteria:
        return False
    return comparison.withheld or comparison.ends_hidden


# By CycleData.no_result. Without one of its reasons, both sides predicted too few matches.
_WHY_NOT_TESTED: Mapping[NoResult | None, str] = {
    "too_few": TOO_FEW,
    "nearly_all_even": NEARLY_ALL_EVEN,
    None: TOO_FEW_BY_BOTH,
}


def _decide(
    run: _Run,
    data: CycleData,
    comparison: Comparison | None,
    sections: Sequence[Section],
    ship: Release | None,
) -> Decision:
    """What the cycle decides if origin is still as it was read when the result is pushed.

    comparison has the numbers also when the report withholds them, or only their intervals.
    """
    if data.no_result is not None or data.untested:
        return not_tested(run.base.plan.rule, _WHY_NOT_TESTED[data.no_result])
    brier, log_loss = _deciding_intervals(comparison)
    return decide(
        rule=run.base.plan.rule,
        brier=brier,
        log_loss=log_loss,
        caps=next((one.caps for one in sections if one.caps is not None), None),
        reason=run.base.plan.reason,
        ships_directly=ship is not None,
        still_current=same_release(run.remote.current, run.base.engine.release),
    )


def _make_files(
    run: _Run, number: int, result: CycleResult, sets: MatchSets
) -> tuple[dict[str, str], dict[str, bytes]]:
    """The public files of the run and its private ones, by name. Nothing is written yet."""
    private = _private_files(result) | {
        SETS_FILE: sets_file(sets, result.compared, result.gap.sets)
    }
    if _adds_to_totals(run, result.data):
        result, breaks = _keep_breaks(run, number, result)
        private |= breaks
    texts = render(result)
    # An engine of its own process reads this package from the disk while the run goes on.
    if running_package() != run.base.package:
        raise ScoreError("the package changed while the score ran. Run score again")
    return texts, private


def _write_files(
    run: _Run, number: int, texts: Mapping[str, str], private: Mapping[str, bytes]
) -> None:
    """Write the files of the run to its private folder, once every public one has passed.

    The report is the last one, and it is there in full or not at all. So a run that has it has
    everything else too, and counts as finished (ended.finished_run).
    """
    store, cycle = run.store, run.names.cycle
    folder = store.run_folder(cycle, number) / _REPORT
    check_public_texts(folder, texts, codes=run.codes, hashes=run.base.hashes)
    files = dict(private)
    files |= {f"{_REPORT}/{name}": text.encode() for name, text in texts.items()}
    report = f"{_REPORT}/{REPORT_FILE}"
    for name in (*(one for one in files if one != report), report):
        store.write_run_file(cycle, number, name, files[name])
    store.flush_run(cycle, number)


def _private_files(result: CycleResult) -> dict[str, bytes]:
    """The private files of the run, once no two of them have one name."""
    data = result.data
    window = {match.match_id for match in data.window}
    locked = {match_id: one for match_id, one in data.locked.items() if match_id in window}
    files = {_LOCKED_PREDICTIONS: predictions_csv(locked)}
    # A candidate that was not tested has no public record of its predictions.
    if data.candidate is not None and not data.untested:
        files[CANDIDATE_PREDICTIONS] = predictions_csv(data.candidate)
    # Some disks take two names that differ only in case for the same file.
    reserved = {
        RUN_FILE,
        SUBMITTERS_FILE,
        SETS_FILE,
        BREAKS_FILE,
        _FAILURE,
        _LOCKED_PREDICTIONS,
        CANDIDATE_PREDICTIONS,
        _REPORT,
    }
    taken: set[str] = set()
    for section in result.sections:
        for name, content in section.private.items():
            path = PurePosixPath(name)
            plain = path.as_posix().casefold()
            if not path.parts or path.parts[0].casefold() in reserved or plain in taken:
                raise ScoreError(
                    f"the section {section.title} gives the private file {name}, and that name "
                    "is taken"
                )
            taken.add(plain)
            files[name] = content
    return files


# The locked run: its push, and the report after it.


def _score_locked(
    run: _Run,
    submitter_check: SubmitterCheck,
    ship: Release | None,
    clock: Clock,
) -> Scored:
    number, _ = _start(run, "locked", submitter_check)
    with _failure_kept(run, number):
        result, sets = _compute(run, submitter_check, ship=ship)
        texts, private = _make_files(run, number, result, sets)
    # Outside of it, because neither a declaration nor a lost connection is a failure of the
    # locked code, which would allow a deviation.
    _check_not_ended_meanwhile(run)
    with _failure_kept(run, number):
        _write_files(run, number, texts, private)
    decision = result.decision
    assert decision is not None

    names, store = run.names, run.store
    decided_at = _utc(clock()).replace(microsecond=0)
    if decided_at.date() != result.run_date:
        raise ScoreError(
            f"the report names {result.run_date} as the day of the score, and it is now another "
            "day in UTC. Nothing was pushed. Run score again"
        )
    predicted = private.get(CANDIDATE_PREDICTIONS)
    record = ScoreRecord(
        format=FORMAT,
        cycle=names.cycle,
        lock_commit=run.locks.commit,
        decided_at=decided_at,
        data_version=run.found.export.data_version,
        matches_sha256=run.found.export.matches_sha256,
        scored_matches=len(result.data.scored),
        candidate_predictions_sha256=None if predicted is None else _sha256(predicted),
        criteria=scored_criteria(decision.criteria, *_shown_intervals(result.comparison)),
        outcome=decision.outcome,
        locked_release=run.base.engine.release,
        ship=ship if decision.outcome == "ships" else None,
        files={name: _sha256(text.encode()) for name, text in texts.items()},
        numbers_withheld=_numbers_withheld(result),
        nearly_all_even=result.data.no_result == "nearly_all_even",
        rating_gap=_gap_word(result.gap),
    )
    data = score_record_bytes(record)
    with tempfile.TemporaryDirectory() as folder:
        builder = CommitBuilder(run.top, Path(folder), run.codes, run.base.hashes)
        commit = builder.commit(
            run.remote.main,
            {f"{names.folder}/{SCORE_FILE}": data.decode()},
            f"Record the result of cycle {names.cycle}",
            "This is the one result of the cycle, from exactly what its lock fixed. A ship\n"
            "counts from the moment that this is public, as METHOD.md, section 9, says.",
        )
    # Written before the push, so that this machine can always tell its own result.
    store.write_run_file(names.cycle, number, f"{_REPORT}/{SCORE_FILE}", data)
    _check_nothing_changed(run, number, result.break_totals)
    _push(run.top, names, commit)
    scored = _finish(run.top, store, names, commit, number, run.codes, run.base.hashes)
    return replace(
        scored,
        criteria=decision.criteria,
        outcome_sentence=decision.outcome_sentence,
        missing_notes=run.missing_notes,
    )


@contextmanager
def _failure_kept(run: _Run, number: int) -> Iterator[None]:
    """Keep the kind of an error that ends a locked run here."""
    try:
        yield
    except Exception as error:
        # Only the kind: its message can hold the code of a match.
        kind = type(error).__name__
        run.store.write_run_file(run.names.cycle, number, _FAILURE, kind.encode())
        raise


def _check_not_ended_meanwhile(run: _Run) -> None:
    """Refuse to write the report of a cycle that was declared ended while the run computed.

    The report would make the run a finished one, beside which the declaration does not count.
    One beside an earlier finished run does not count now, and stops nothing here.
    """
    cycle = run.names.cycle
    if cycle in _read_ended(run.top, remote_refs(run.top, *_REFS), run.store):
        raise ScoreError(
            f"{ended_file(cycle)} came onto main while this run computed, and declares that cycle "
            f"{cycle} ended without a result. So no report was written"
        )


def _check_nothing_changed(run: _Run, number: int, totals: BreakTotals | None) -> None:
    """Refuse to push a result that was not made from what origin and the records hold now.

    This is the last step before the push. A mere look or a note that the report would not
    show stops it too, so there is one rule for all. A repeat has everything but the counts
    that were not monitored: this run has written its report, and that ends the monitoring.
    """
    cycle, kept = run.names.cycle, run.kept
    # First, because another locked run that was quicker changes the log as well.
    if remote_refs(run.top, *_REFS) != run.remote.refs:
        raise ScoreError(
            "main, a cycle's tag or a score branch moved on origin while the score ran, and "
            f"nothing was pushed. Run score again{_too_late_to_monitor(run)}"
        )
    now = _read_kept(run.store, cycle, leave_out=number)
    if now.log != kept.log:
        change = f"another run of cycle {cycle} was logged"
    elif (now.other_runs, now.written) != (kept.other_runs, kept.written):
        change = f"another run of cycle {cycle} ended"
    elif now.notes != kept.notes:
        change = f"a note on cycle {cycle} was written"
    elif now.monitored != kept.monitored:
        change = f"a count of cycle {cycle} was monitored"
    elif others := _finished_meanwhile(run, totals):
        change = f"a run of cycle {others[0]} made its report, or its records became unreadable,"
    else:
        return
    raise ScoreError(
        f"{change} while this one was computed, and the report does not have it. Nothing was "
        f"pushed. Run score again{_too_late_to_monitor(run)}"
    )


def _finished_meanwhile(run: _Run, totals: BreakTotals | None) -> list[int]:
    """The other cycles with a finished run that the totals of this report do not know of.

    Without any look at them this report has no totals, so it cannot disagree with another.
    """
    if totals is None:
        return []
    finished, unknown = _finished_elsewhere(run)
    return sorted({*finished, *unknown} - {*totals.unpublished, *totals.unread})


def _too_late_to_monitor(run: _Run) -> str:
    """What to add to a refusal that comes after the report was written, if a count waits."""
    cycle = run.names.cycle
    waiting = _not_monitored(run.store, cycle, read_monitoring(run.store, cycle))
    if not waiting:
        return ""
    return (
        f". The next report will call these counts not monitored: {', '.join(map(str, waiting))}. "
        "A run has written its report, and monitor then leaves the cycle alone"
    )


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _push(top: Path, names: CycleNames, commit: str) -> None:
    """Push the branch and the tag together. This is the moment of the decision.

    A push can land although git reports a failure, so origin is asked then.
    """
    try:
        git(
            top,
            "push",
            "--atomic",
            "--no-verify",
            "--no-follow-tags",
            "origin",
            f"{commit}:{names.branch}",
            f"{commit}:{names.score_tag}",
        )
    except GitError as error:
        try:
            landed = remote_refs(top, *_REFS).get(names.score_tag)
        except GitError:
            raise ScoreError(
                f"the push failed, and origin cannot say whether the result reached it: {error}. "
                "Run score again."
            ) from error
        if landed is None:
            raise ScoreError(
                f"the push failed, and origin does not show the result: {error}. Run score "
                "again. It computes the same numbers."
            ) from error
        if landed != commit:
            raise ScoreError(
                f"the push failed, because origin already has a result of cycle {names.cycle} "
                f"at {landed}: {error}"
            ) from error


def _finish(
    top: Path,
    store: Records,
    names: CycleNames,
    tagged: str,
    number: int,
    codes: frozenset[str],
    hashes: frozenset[str],
) -> Scored:
    """Commit the report of a public result. A second run can do this again."""
    try:
        return _commit_report(top, store, names, tagged, number, codes, hashes)
    except (OpenEvalError, OSError) as error:
        raise ScoreError(
            f"the result of cycle {names.cycle} is public on origin, and the commit with its "
            f"report could not be made: {error}. Run score again to finish. It computes nothing."
        ) from error


def _commit_report(
    top: Path,
    store: Records,
    names: CycleNames,
    tagged: str,
    number: int,
    codes: frozenset[str],
    hashes: frozenset[str],
) -> Scored:
    record = parse_score_record(
        store.run_file(names.cycle, number, f"{_REPORT}/{SCORE_FILE}"), names.cycle
    )
    texts = {}
    for name, digest in record.files.items():
        data = store.run_file(names.cycle, number, f"{_REPORT}/{name}")
        if _sha256(data) != digest:
            raise ScoreError(f"{name} in the folder of run {number} is not what score.json names")
        texts[f"{names.folder}/{name}"] = data.decode()
    commit = _commit_to_branch(
        top,
        names.branch,
        tagged,
        texts,
        codes,
        hashes,
        f"Add the report of cycle {names.cycle}",
    )
    return Scored(
        cycle=names.cycle,
        run=number,
        branch=names.branch,
        commit=commit,
        report=f"{names.folder}/{REPORT_FILE}",
        folder=store.run_folder(names.cycle, number),
        record=record,
        tagged=tagged,
        compared=_compared_then(store, names.cycle, number),
    )


def _compared_then(store: Records, cycle: int, number: int) -> Compared:
    """What the run found when it was computed, which its report says too."""
    try:
        return read_sets(store, cycle, number).compared
    except OpenEvalError:
        return Compared(unknown=True)


def _commit_to_branch(
    top: Path,
    branch: str,
    parent: str,
    texts: Mapping[str, str],
    codes: frozenset[str],
    hashes: frozenset[str],
    subject: str,
) -> str:
    """Commit the texts on parent as a new local branch, unless it has just that already.

    The checkout and its branch stay as they are.
    """
    with tempfile.TemporaryDirectory() as folder:
        builder = CommitBuilder(top, Path(folder), codes, hashes)
        body = "METHOD.md, section 15, asks that a person reads the report before it is pushed."
        commit = builder.commit(parent, texts, subject, body)
    there = git(top, "for-each-ref", "--format=%(objectname)", branch).decode().strip()
    if not there:
        # The empty value is what git expects there now, so it never replaces a branch.
        git(top, "update-ref", branch, commit, "")
        return commit
    if _tree_and_parents(top, there) != _tree_and_parents(top, commit):
        raise ScoreError(
            f"the branch {branch.removeprefix('refs/heads/')} in {top} holds something else than "
            "this report. If it holds your changes to the report, go on with that branch. "
            "Otherwise delete it"
        )
    return there


def _tree_and_parents(top: Path, commit: str) -> bytes:
    return git(top, "rev-parse", f"{commit}^{{tree}}", f"{commit}^@")


def _finish_earlier(
    top: Path, store: Records, names: CycleNames, refs: Mapping[str, str]
) -> Scored:
    """Finish the run whose result is public, if this machine has it. This computes nothing."""
    cycle, tagged = names.cycle, refs[names.score_tag]
    exists = f"cycle {cycle} already has its result, at the tag cycle-{names.label}-score"
    fetch(top, names.score_tag)
    found = find_public_run(top, store, names, tagged)
    if found is None:
        raise ScoreError(f"{exists}. Another run of it is a deviation and needs --deviation")
    if MAIN in refs:
        fetch(top, MAIN)
        report = f"{names.folder}/{REPORT_FILE}"
        if files_at(top, refs[MAIN], report):
            raise ScoreError(f"{exists}, and its report is on main. Another run needs --deviation")
    number, run = found
    # The run stood at the lock, whose objects this repository may not have.
    fetch(top, names.lock_tag)
    listed = files_at(top, run.commit, HASH_LIST.as_posix())
    hashes = parse_hashes(listed.get(HASH_LIST.as_posix(), b""), HASH_LIST.as_posix())
    # score.json has the hashes of the texts, which were checked with every code before its push.
    codes = own_codes(store, cycle)
    return _finish(top, store, names, tagged, number, codes, hashes)


def find_public_run(
    top: Path, store: Records, names: CycleNames, tagged: str
) -> tuple[int, RunRecord] | None:
    """The logged run whose result the score tag holds, or None when this machine has no such run.

    The commit that the tag names must be in this repository, so the tag is fetched before.
    """
    name = f"{names.folder}/{SCORE_FILE}"
    public = files_at(top, tagged, name).get(name)
    log = read_run_records(store, names.cycle).items()
    return next((one for one in log if _is_public(store, names.cycle, *one, public)), None)


def _is_public(
    store: Records, cycle: int, number: int, run: RunRecord, public: bytes | None
) -> bool:
    """Whether the public score.json is the one that this run was about to push."""
    if run.kind != "locked":
        return False
    path = store.run_folder(cycle, number) / _REPORT / SCORE_FILE
    return path.is_file() and path.read_bytes() == public


# A deviation: evidence only, and never pushed from here.


def _score_deviation(run: _Run, submitter_check: SubmitterCheck) -> Scored:
    number, deviation = _start(run, "deviation", submitter_check)
    result, sets = _compute(run, submitter_check, deviation=deviation)
    texts, private = _make_files(run, number, result, sets)
    _write_files(run, number, texts, private)
    names = run.names
    # The report says whether there is a locked result.
    if remote_refs(run.top, *_REFS).get(names.score_tag) != run.remote.refs.get(names.score_tag):
        raise ScoreError(
            f"the result of cycle {names.cycle} changed on origin while the deviation ran, so its "
            "report is not true any more. Run score again"
        )
    folder = f"{names.folder}/deviation-{deviation}"
    commit = _commit_to_branch(
        run.top,
        names.deviation_branch(deviation),
        run.remote.main,
        {f"{folder}/{name}": text for name, text in texts.items()},
        run.codes,
        run.base.hashes,
        f"Add deviation {deviation} of cycle {names.cycle}",
    )
    return Scored(
        cycle=names.cycle,
        run=number,
        branch=names.deviation_branch(deviation),
        commit=commit,
        report=f"{folder}/{REPORT_FILE}",
        folder=run.store.run_folder(names.cycle, number),
        record=None,
        tagged=None,
        compared=result.compared,
        missing_notes=run.missing_notes,
    )


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "score", help="score a locked cycle once, from its export day on, and publish the result"
    )
    parser.add_argument(
        "--repo", type=Path, required=True, help="a clean checkout of the cycle's lock tag"
    )
    parser.add_argument("--data", type=Path, required=True, help="the folder with the export")
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.add_argument("--cycle", type=cycle_number, required=True, help="the cycle to score")
    parser.add_argument(
        "--submitter-check",
        choices=get_args(SubmitterCheck),
        help="whether the private list of matches per submitter showed anything. "
        "Without this, the list is written and nothing is scored",
    )
    parser.add_argument(
        "--candidate-wheel", type=Path, metavar="PATH", help="the wheel of an engine candidate"
    )
    parser.add_argument(
        "--deviation",
        metavar="REASON",
        help="why the cycle is run on something else than its lock fixed, or run again "
        "(the report shows it, and the run is evidence only)",
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    done = run_score(
        args.repo,
        args.data,
        args.records,
        args.cycle,
        submitter_check=args.submitter_check,
        candidate_wheel=args.candidate_wheel,
        deviation=args.deviation,
    )
    if isinstance(done, SubmittersListed):
        lines = _say_listed(done, args.repo, args.records)
    elif done.record is None:
        lines = _say_deviation(done)
    else:
        lines = _say_result(done, done.record)
    for line in lines:
        say(line)
    if isinstance(done, Scored):
        for line in _privacy_warning(done.compared):
            say(line)
        for subject in done.missing_notes:
            kind = "finding" if subject.about == "alarm" else "reason"
            say(
                f"The report says that no {kind} is recorded for {subject.words}. Only a report "
                "that is made after a note can give one: "
                f"{_note_command(subject, args.repo, args.records, done.cycle)}"
            )
        if done.record is not None and done.missing_notes:
            say(
                "To give a reason in this report, edit report.md before you push it "
                "(cycles/README.md, step 6 of the scoring)."
            )
        for line in _next_commands(done, args.repo):
            say(line)
    return 0


def _note_command(subject: NoteSubject, repo: Path, records: Path, cycle: int) -> str:
    """The command with whole paths, so that it works from any folder."""
    return subject.command(repo.resolve(), records.resolve(), cycle)


def _say_listed(listed: SubmittersListed, repo: Path, records: Path) -> Iterator[str]:
    yield f"The matches per submitter of cycle {listed.cycle} are in {listed.path}"
    yield "No result was computed."
    if listed.no_estimates is not None:
        yield (
            f"{listed.no_estimates}. So the report will have no comparison with the players' own "
            "estimates (METHOD.md, section 11)."
        )
        if not listed.is_deviation:
            yield (
                "This run fixed the export of the cycle, so the file cannot be added to it any "
                "more. open-eval validate says before that whether it is there."
            )
    if listed.to_monitor:
        yield (
            "Counts of the cycle that are not monitored yet: "
            f"{', '.join(map(str, listed.to_monitor))}. Monitor them before the score, because "
            "the report says which counts were: "
            f"{shlex.join(['open-eval', 'monitor', '--records', str(records.resolve())])}"
        )
    for subject in listed.missing_notes:
        command = _note_command(subject, repo, records, listed.cycle)
        if subject.cycle is not None:
            yield (
                f"No finding is recorded for {subject.words}. Record it before the score, so that "
                f"the report can give it: {command}"
            )
        elif subject.about == "alarm":
            yield (
                f"No finding is recorded for {subject.words}. score is refused until there is "
                f"one: {command}"
            )
        else:
            yield (
                f"No reason is recorded for {subject.words}. Record it before the score, so that "
                f"the report can give it: {command}"
            )
    yield (
        "Look at the list (METHOD.md, section 13). Then run the same command again with "
        "--submitter-check found or --submitter-check nothing-found."
    )


def _say_result(scored: Scored, record: ScoreRecord) -> Iterator[str]:
    names = CycleNames(scored.cycle)
    yield f"Cycle {scored.cycle} is scored, and its result is public."
    yield f"tag: {names.score_tag.removeprefix('refs/tags/')} at {scored.tagged}"
    yield f"scored matches: {record.scored_matches}"
    for one in scored.criteria:
        yield one.sentence if one.outside is None else f"{one.sentence} {one.outside}"
    if scored.outcome_sentence is not None:
        yield scored.outcome_sentence
    yield f"outcome: {record.outcome}"
    if record.ship is not None:
        yield (
            f"Engine {record.ship.engine_version} with the set {record.ship.parameter_set} ships. "
            "The pin and release.json must move to it by a pull request of their own, before any "
            "later window is scored."
        )


def _say_deviation(scored: Scored) -> Iterator[str]:
    yield (
        f"This run of cycle {scored.cycle} is a deviation, so it is evidence only. It decides "
        "nothing, and nothing was pushed."
    )


def _privacy_warning(compared: Compared) -> Iterator[str]:
    if not (compared.differs or compared.unknown):
        return
    found = []
    if compared.differs:
        found.append(
            "An earlier report of this cycle is not built on the same matches as this one."
        )
    if compared.unknown:
        found.append("Another report of this cycle could not be compared with this one.")
    yield (
        f"WARNING: do not publish this report before the maintainer agrees. {' '.join(found)} A "
        "reader who has both reports could work out the results of some matches."
    )


def _next_commands(scored: Scored, repo: Path) -> Iterator[str]:
    """Where the report is, and the commands that publish it once it was read."""
    branch, here = scored.branch.removeprefix("refs/heads/"), shlex.quote(str(repo.resolve()))
    title = f"Report on cycle {scored.cycle}"
    if scored.record is None:
        number = branch.rpartition("-")[2]
        title = f"Report on deviation {number} of cycle {scored.cycle}"
    yield f"The report is on the local branch {branch}. The private files are in {scored.folder}"
    yield "Read the report through before you push it (METHOD.md, section 15)."
    yield f"read: git -C {here} show {branch}:{scored.report}"
    yield f"push: git -C {here} push origin {branch}"
    yield (
        f"open the pull request: cd {here} && gh pr create --base main --head {branch} "
        f"--title {shlex.quote(title)} --body 'Refs #9'"
    )
