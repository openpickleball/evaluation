# SPDX-License-Identifier: AGPL-3.0-or-later
"""Delete the exports that no rule needs any more, and all that was made from them.

METHOD.md section 14 has the rules. A deletion is final. So everything is worked out and
checked before a file goes, the reports, plans and lock tags are those of origin, and any
doubt is a refusal that deletes nothing.
"""

import argparse
import calendar
import hashlib
import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from itertools import count as count_from
from pathlib import Path

from . import OpenEvalError
from .clock import Clock, utc_now
from .commits import CheckoutError, check_addresses, fetch, origin_address, remote_refs
from .count import CountRun, read_runs
from .cycle_plan import CyclePlanError, FittedValue, cycle_label, parse_cycle_plan
from .dataset import MATCHES_FILE
from .ended import EndedError, ended_file, late_cycles, read_ended
from .held_exports import locks_of
from .lock_correction import read_lock
from .lock_record import LockRecord
from .monitor import has_report
from .monitor_record import MonitoringRecordError, uses_of_counts
from .output import say
from .paths import GitError, checkout_top, git
from .records import (
    LOCK_FILE,
    RULES,
    Deletion,
    Export,
    Records,
    RecordsError,
    Rule,
    counts_file,
    is_there,
    open_records,
)
from .releases import read_score_records
from .run_record import RunRecord, first_scoring_run, read_run_records, runs_to_compare
from .score import REPORT_FILE, find_public_run
from .score_sources import (
    MAIN,
    CorrectedLockError,
    CycleNames,
    ScoreError,
    planned_at,
    public_deviations,
    read_chain,
    read_public_lock,
)
from .source import files_at
from .typed_json import JsonError, decode
from .window_counts import UnreadableCountsError, WindowCountsError, parse_counts

DAYS_AFTER_REPORT = 90
MONTHS = 18
_WEEK = timedelta(days=7)
_LOCK_TAG = re.compile("refs/tags/cycle-([0-9]{2,})-lock")
_PLAN = re.compile("cycles/([0-9]{2,})/cycle\\.json")
_REPORT = re.compile("cycles/([0-9]{2,})/(?:deviation-[1-9][0-9]*/)?report\\.md")
_LOCKED = re.compile("cycles/([0-9]{2,})/lock(?:-r[1-9][0-9]*)?\\.md")
_GUIDE = "cycles/README.md"
_FROM_BACKUP = "Put back the right one from the encrypted backup"
_FROM_MACHINE = f"{_FROM_BACKUP}, or copy it here from another machine that made it"


class RetentionError(OpenEvalError):
    """What can be deleted cannot be told for sure, or something has to be done first."""


class RecordAndLockError(RetentionError, MonitoringRecordError):
    """A count or its record cannot be used, and the lock of its cycle is away too.

    It says all that there is to do, so the general way out does not follow it.
    """


@dataclass(frozen=True)
class Kept:
    """An export that stays, and why. waits says that monitor still has to handle a count of it."""

    data_version: str
    reason: str
    waits: bool = False


@dataclass(frozen=True)
class Retention:
    """What goes and what stays. stuck names what is left over and has to be settled by hand.

    origin is the address that can be shown, and main the commit of its branch main.
    """

    today: date
    origin: str | None
    main: str
    due: tuple[Deletion, ...]
    kept: tuple[Kept, ...]
    stuck: tuple[str, ...]


@dataclass
class _Named:
    """What the records and the plans say of one export.

    cycles are those that use it, each with the last day on which a run of it read the
    export. A count uses it only until the next one, unless why gives the reason for which
    a cycle needs the export of a count for longer. moments are the times of all that read
    it, and counts_files the chain counts that the runs name.
    """

    hashes: set[str] = field(default_factory=set)
    moments: set[datetime] = field(default_factory=set)
    cycles: dict[int, date | None] = field(default_factory=dict)
    why: dict[int, list[str]] = field(default_factory=dict)
    counts: list[CountRun] = field(default_factory=list)
    waiting: list[CountRun] = field(default_factory=list)
    unfinished: list[int] = field(default_factory=list)
    folders: set[Path] = field(default_factory=set)
    counts_files: set[str] = field(default_factory=set)

    def use(self, cycle: int, run_day: date | None = None) -> None:
        days = [day for day in (self.cycles.get(cycle), run_day) if day is not None]
        self.cycles[cycle] = max(days, default=None)


@dataclass(frozen=True)
class _Origin:
    """What origin's main and its lock tags say.

    reports are the days of the last ones, by cycle. over are the days from which a cycle
    that has its result with its report, or was declared ended, holds its exports 90 days
    more. late are those whose lock was declared too late to count. deviations are the numbers
    of the public ones, by cycle.
    """

    reports: Mapping[int, date]
    over: Mapping[int, date]
    late: Collection[int]
    fitted: Collection[tuple[int, str]]
    results: Mapping[int, str]
    deviations: Mapping[int, Collection[int]]
    address: str | None
    main: str


def last_report(top: Path, main: str, cycle: int) -> date | None:
    """The UTC date on which the last report of a cycle came onto main, or None without one.

    main is a commit of it that is here with its whole history. The date is that of the
    commit on main that brought the report, also when it was written long before.
    """
    folder = CycleNames(cycle).folder
    there = [name for name in files_at(top, main, folder) if _REPORT.fullmatch(name)]
    return _last_day_on_main(top, main, there, f"a report of cycle {cycle}") if there else None


def _check_whole(top: Path, what: str) -> None:
    """Refuse a shallow checkout, whose first commit seems to bring every file."""
    if git(top, "rev-parse", "--is-shallow-repository").strip() != b"false":
        raise RetentionError(
            f"{top} is a shallow checkout, which does not say when {what} came onto main. "
            "Run git fetch --unshallow there"
        )


def _last_day_on_main(top: Path, main: str, names: Sequence[str], what: str) -> date:
    """The UTC date on which the last of these files, which main has, came onto it."""
    _check_whole(top, what)
    log = ("log", "--first-parent", "-m", "--no-renames", "--diff-filter=A", "--format=%cI")
    found = git(top, *log, main, "--", *names).decode().split()
    if not found:
        raise RetentionError(f"no commit of main brought {what}. Use a new clone for --repo")
    return max(datetime.fromisoformat(one).astimezone(UTC).date() for one in found)


def _last_held_day(over: date, read_on: date | None) -> date:
    """The last day on which a cycle still holds an export.

    over is the day of its last report, or of the declaration that it ended when that was
    later. read_on is the day of the cycle's last run on that export. The report of a run
    after the last report is still to come, so the days then start with that run. This is about
    keeping the export. The check of an engine release goes by the report alone.
    """
    return max(over, read_on or over) + timedelta(days=DAYS_AFTER_REPORT)


def _day(moment: datetime) -> date:
    return moment.astimezone(UTC).date()


def month_limit(first_day: date) -> date:
    """The same day 18 calendar months later, or the last day of that month."""
    years, month = divmod(first_day.month - 1 + MONTHS, 12)
    year = first_day.year + years
    last = calendar.monthrange(year, month + 1)[1]
    return date(year, month + 1, min(first_day.day, last))


def read_retention(
    records: Path, repo: Path, *, keep: Collection[str] = (), clock: Clock = utc_now
) -> tuple[Records, Retention]:
    """Which exports are due and which stay. This changes nothing but git's objects."""
    now = clock()
    if now.utcoffset() is None:
        raise RetentionError("the clock gives no time zone. Use one that does")
    today = _day(now)
    store = open_records(records)
    if not store.root.is_dir():
        raise RetentionError(f"{store.root} is not a folder. Give the right one with --records")
    store.check_exports_folder()
    kept = store.exports()
    for version in keep:
        if version not in kept:
            raise RetentionError(
                f"--keep {version}: no export with this data version is kept. "
                "Run this again without that --keep"
            )
    origin = _read_origin(checkout_top(repo), store)
    named = _read_named(store, origin)
    _check_there(store, named, kept)
    _check_clock(store, named, kept, today)
    due, stay, stuck = [], [], [*_undated(store)]
    newest = max(
        (run.run_at for one in named.values() for run in one.counts),
        default=None,
    )
    for version in sorted(kept.keys() | named.keys()):
        one = named.get(version, _Named())
        files = _files(store, version, one, kept.get(version, frozenset()))
        if not files:
            continue
        first_day = _first_day(store, version, one)
        rule = _rule_that_is_due(store, version, one, first_day, origin, newest, today, keep)
        if isinstance(rule, Kept):
            stay.append(_with_waiting(rule, one, newest))
            continue
        if not one.hashes and MATCHES_FILE not in kept[version]:
            stuck.append(
                f"{store.export_folder(version)} has files of an export and no {MATCHES_FILE}, and "
                "no record names it. Look at the folder, and delete it by hand"
            )
            continue
        deletion = Deletion(
            data_version=version,
            matches_sha256=_matches_sha256(store, version, one),
            first_day=first_day,
            deleted_at=now.astimezone(UTC),
            rule=rule,
            files=files,
        )
        store.check_deletion(deletion)
        due.append(deletion)
    return store, Retention(
        today,
        origin.address,
        origin.main,
        tuple(due),
        tuple(stay),
        tuple(stuck),
    )


# What is read.


def _read_origin(top: Path, store: Records) -> _Origin:
    check_addresses(top)
    _check_whole(top, "a report")
    refs = remote_refs(top, MAIN, "refs/tags/cycle-*")
    if MAIN not in refs:
        raise RetentionError("the remote origin has no branch main. Is --repo the right checkout?")
    main = refs[MAIN]
    fetch(top, MAIN)
    tags = {
        int(tag[1]): (name, commit)
        for name, commit in refs.items()
        if (tag := _LOCK_TAG.fullmatch(name))
    }
    _check_tags(top, store, tags)
    for cycle, (_, commit) in tags.items():
        finished = cycle in store.locked_cycles()
        with _named_in(store.lock_folder(cycle, None if finished else commit)):
            _check_lock(top, refs, store, cycle, commit)
    scores = read_score_records(top, refs)
    results = {cycle: scored.record.matches_sha256 for cycle, scored in scores.items()}
    fitted = set()
    on_main = files_at(top, main, "cycles")
    reported = {int(found[1]) for name in on_main if (found := _REPORT.fullmatch(name))}
    plans = [(name, on_main, "main") for name in on_main if _PLAN.fullmatch(name)]
    for cycle, (_, commit) in tags.items():
        name = f"{CycleNames(cycle).folder}/cycle.json"
        files = files_at(top, commit, name)
        if name not in files:
            raise RetentionError(
                f"the tag cycle-{cycle_label(cycle)}-lock has no {name}. "
                "Is --repo a checkout of the right repository?"
            )
        plans.append((name, files, f"the tag cycle-{cycle_label(cycle)}-lock"))
    for name, files, _ in plans:
        cycle = int(_PLAN.fullmatch(name)[1])
        value = parse_cycle_plan(files[name], cycle).fitted_value
        if value is not None:
            fitted.add((cycle, value.data_version))
    ended = read_ended(top, main, refs, store)
    late = late_cycles(ended)
    # The next lock takes the place of a late one with the plan that was merged for it. The
    # newest lock can still turn out to be late.
    for cycle in {*late, *([max(tags)] if tags else [])}:
        value = _replaced_value(top, tags[cycle][1], cycle)
        if value is not None:
            fitted.add((cycle, value.data_version))
    reports = {}
    for cycle in sorted(reported):
        day = last_report(top, main, cycle)
        if day is not None:
            reports[cycle] = day
    over = {
        cycle: day
        for cycle, day in reports.items()
        if cycle in results and f"{CycleNames(cycle).folder}/{REPORT_FILE}" in on_main
    }
    for cycle in ended:
        what = f"the declaration that cycle {cycle} ended"
        day = _last_day_on_main(top, main, [ended_file(cycle)], what)
        over[cycle] = max(day, reports.get(cycle, day))
    merged = {int(found[1]) for name in on_main if (found := _LOCKED.fullmatch(name))}
    _check_records(store, tags.keys(), reports.keys() | results.keys(), merged, late)
    for cycle, scored in scores.items():
        with _named_in(store.scores_folder(cycle)):
            run = find_public_run(top, store, CycleNames(cycle), scored.commit)
        if run is None:
            raise RetentionError(
                f"{store.root} does not have the run that gave the result of cycle {cycle} on "
                f"origin. Is this the right repository? {_FROM_MACHINE}"
            )
    deviations = {cycle: public_deviations(on_main, CycleNames(cycle)) for cycle in reported}
    address = origin_address(top)
    return _Origin(reports, over, late, fitted, results, deviations, address, main)


def _replaced_value(top: Path, locked: str, cycle: int) -> FittedValue | None:
    """The fitted value in the plan of a cycle that its lock replaced by the standard plan."""
    source = planned_at(top, locked, cycle)
    folder = CycleNames(cycle).folder
    files = files_at(top, source, f"{folder}/plan.md", f"{folder}/cycle.json")
    if source == locked or len(files) < 2:
        return None
    # The lock read this plan, so it can be read.
    return parse_cycle_plan(files[f"{folder}/cycle.json"], cycle).fitted_value


def _check_tags(top: Path, store: Records, tags: Mapping[int, tuple[str, str]]) -> None:
    """Refuse unless the lock tags of origin are here too, and are the locks of the records."""
    listed = git(
        top,
        "for-each-ref",
        "--format=%(refname) %(objectname) %(*objectname)",
        "refs/tags/cycle-*-lock",
    )
    here = {name: ids[-1] for name, *ids in map(str.split, listed.decode().splitlines())}
    for name, commit in tags.values():
        if here.get(name) != commit:
            raise RetentionError(
                f"the checkout does not have {name.removeprefix('refs/tags/')} as origin has it. "
                "Run git fetch --tags there"
            )
    locked = set(store.locked_cycles())
    for cycle in sorted(locked ^ tags.keys()):
        if cycle in locked:
            raise RetentionError(
                f"the records have a lock of cycle {cycle}, and origin has no tag of it. "
                "Is this the right repository? If it is, push the tag again"
            )
        # A lock that stopped after its push has its record under another name.
        if tags[cycle][1] not in store.pending(cycle):
            raise RetentionError(
                f"origin has a lock of cycle {cycle}, and {store.root} has none. "
                f"Is its disk there? {_FROM_MACHINE}"
            )


def _check_lock(
    top: Path, refs: Mapping[str, str], store: Records, cycle: int, commit: str
) -> None:
    """Refuse a lock on origin that is not the one of the records, whatever its number is.

    Else another repository, such as one for a rehearsal, would say what this one needs.
    """
    if cycle in store.locked_cycles():
        try:
            chain = read_chain(top, refs, store, cycle)
        except CorrectedLockError:
            # Its lock.md has the commit, and the parent may only be right once it is corrected.
            read_public_lock(top, refs, store, read_lock(store, cycle))
            return
    else:
        record = decode(LockRecord, store.pending_lock(cycle, commit))
        if record.cycle != cycle:
            raise RetentionError(
                f"the unfinished lock of cycle {cycle} is of cycle {record.cycle}. {_FROM_BACKUP}"
            )
        chain = read_public_lock(top, refs, store, record)
    if chain.taken_from != chain.in_force.commit:
        raise RetentionError(
            f"the lock of cycle {cycle} on origin was made from {chain.taken_from}, and the record "
            f"in {store.root} says {chain.in_force.commit}. Is this the right repository? If it "
            "is, correct the record with open-eval relock"
        )


def _check_records(
    store: Records,
    tagged: Collection[int],
    published: Collection[int],
    merged: Collection[int],
    late: Collection[int],
) -> None:
    """Refuse records of which a part seems to be away, because what it names is then unknown.

    count, monitor, score, note and relock all need a finished lock. So any folder that one of
    them made for a cycle shows that there was a lock.
    """
    locked = set(store.locked_cycles())
    # Cycles lock in order, so a public one shows that all before it locked.
    last_public = max((*tagged, *published, *merged), default=0)
    for cycle in sorted({*store.cycles(), *range(1, last_public + 1)}):
        missing = None
        if cycle + 1 in tagged and not store.counts(cycle) and not _needs_none(store, cycle, late):
            missing = "count"
        elif cycle in published and not store.runs(cycle):
            missing = "score run"
        elif cycle not in locked:
            _check_no_lock(store, cycle, cycle in tagged, cycle <= last_public)
        if missing is not None:
            raise RetentionError(
                f"{store.root} has no {missing} of cycle {cycle}, and there was one. "
                f"Is its disk there? {_FROM_MACHINE}"
            )


def _needs_none(store: Records, cycle: int, late: Collection[int]) -> bool:
    """Whether the next cycle locked without a count of this one, whose lock was too late.

    That lock then has the stop that the late one had. Another one shows that a count is lost.
    """
    if cycle not in late:
        return False
    stops = []
    for one in (cycle, cycle + 1):
        if one not in store.locked_cycles():
            return True  # An unfinished lock is not read here, so the declaration has to do.
        stops.append(read_lock(store, one).previous)
    return stops[0] == stops[1]


def _check_no_lock(store: Records, cycle: int, tagged: bool, public: bool) -> None:
    """Refuse a cycle without a finished lock when a folder or origin shows that there was one."""
    folders = store.shown_locked(cycle)
    if not folders and (tagged or not public):
        return
    # Its tag is on origin, so the unfinished lock is that of the tag.
    if tagged:
        lock = (
            f"the lock of cycle {cycle} is unfinished in {store.root}, and origin has its tag. "
            f"Run open-eval lock for cycle {cycle} again, which finishes it"
        )
    else:
        lock = _lock_away(store, cycle, folders, public)
    try:
        _check_counts_there(store, cycle)
    except MonitoringRecordError as error:
        raise RecordAndLockError(f"{error}. Also, {lock}") from None
    except RecordsError as error:
        raise RecordAndLockError(
            f"{error}. {_FROM_MACHINE}. Without a good copy see {_GUIDE}. Also, {lock}"
        ) from None
    raise RetentionError(lock)


def _lock_away(store: Records, cycle: int, folders: Sequence[Path], public: bool) -> str:
    """What to do about a lock that is away. It never says to delete a folder."""
    judging = f", judging by {' and '.join(map(str, folders))}" if folders else ""
    away = (
        f"{store.root} has no lock of cycle {cycle}, and there was one{judging}. "
        f"Is its disk there? {_FROM_MACHINE}"
    )
    if public:
        return away
    those = "that folder is" if len(folders) == 1 else "those folders are"
    return (
        f"{away}. If cycle {cycle} never locked, {those} "
        "not of these records, and can be moved out of the records folder"
    )


def _read_named(store: Records, origin: _Origin) -> dict[str, _Named]:
    """Every export that a record or a plan names, with all that decides when it can go."""
    named: dict[str, _Named] = {}

    def of(version: str, sha256: str | None = None, moment: datetime | None = None) -> _Named:
        one = named.setdefault(version, _Named())
        if sha256 is not None:
            one.hashes.add(sha256)
        if moment is not None:
            one.moments.add(moment)
        return one

    for cycle in store.cycles():
        _check_counts_there(store, cycle)
        with _named_in(store.counts_folder(cycle)):
            counts = read_runs(store, cycle)
        for count in counts:
            of(count.data_version, count.matches_sha256, count.run_at).counts.append(count)
        later = cycle in store.locked_cycles() and not has_report(store, cycle)
        uses = uses_of_counts(store, cycle, monitored_later=later)
        for count in uses.waiting:
            of(count.data_version).waiting.append(count)
        for version, why in uses.lasting:
            of(version).use(cycle)
            of(version).why.setdefault(cycle, []).append(why)
        for finished, folder, data in locks_of(store, cycle):
            with _named_in(folder):
                lock = decode(LockRecord, data)
            one = of(lock.data_version, lock.matches_sha256, lock.locked_at)
            one.folders.add(folder)
            if finished:
                one.use(cycle)
            else:
                one.unfinished.append(cycle)
        with _named_in(store.scores_folder(cycle)):
            runs = read_run_records(store, cycle)
        for number, run in runs.items():
            one = of(run.data_version, run.matches_sha256, run.started_at)
            one.folders.add(store.run_folder(cycle, number))
            one.counts_files.add(counts_file(run.counts_sha256))
            one.use(cycle, _day(run.started_at))
        # The report of the next cycle whose lock counts compares this window with one of them.
        following = next(one for one in count_from(cycle + 1) if one not in origin.late)
        for run in _compared(runs, origin.results.get(cycle), origin.deviations.get(cycle, ())):
            of(run.data_version).use(following)
    for cycle, version in origin.fitted:
        of(version).use(cycle)
    return named


def _check_counts_there(store: Records, cycle: int) -> None:
    """Refuse a monitoring record whose count has no record, as monitor does.

    The count said which export it read and whether it set the stopping date. No other record
    can stand for it.
    """
    # Before the counts, because a count is recorded before it is monitored.
    monitored = store.monitoring(cycle)
    folder = store.counts_folder(cycle)
    with _named_in(folder):
        # Also those after the stopping date, which monitoring does not handle.
        counted = {run.run_date for run in read_runs(store, cycle)}
    if lost := ", ".join(map(str, sorted(monitored.keys() - counted))):
        raise MonitoringRecordError(
            f"there is a monitoring record of {lost} of cycle {cycle}, and {folder} has no record "
            "of its count, so nothing shows what the export of that count is needed for. "
            f"{_FROM_MACHINE}, and then run this again. Without a good copy see {_GUIDE}"
        )


@contextmanager
def _named_in(folder: Path) -> Iterator[None]:
    """Say of a damaged record which folder has it."""
    try:
        yield
    except JsonError as error:
        raise RecordsError(f"a record in {folder} cannot be read: {error}") from None


def _compared(
    runs: Mapping[int, RunRecord], result: str | None, public: Collection[int]
) -> tuple[RunRecord, ...]:
    """The runs whose export a score of the next cycle can read, as read_earlier chooses them.

    Which one it is depends on when the export of that cycle is made, which nobody knows yet.
    """
    if found := runs_to_compare(runs, result, public):
        return found
    other = first_scoring_run(runs) or next(iter(runs.values()), None)
    return () if other is None else (other,)


def _check_there(
    store: Records, named: Mapping[str, _Named], kept: Mapping[str, frozenset[str]]
) -> None:
    """Refuse a folder of exports whose disk may be away."""
    for version, one in named.items():
        if one.hashes and version not in kept:
            store.check_deleted(store.export_folder(version) / MATCHES_FILE)


def _check_clock(
    store: Records, named: Mapping[str, _Named], kept: Collection[str], today: date
) -> None:
    """Refuse a clock behind a record, or a record that a wrong clock put too late.

    Else what was read after such a deletion would seem to be what it left.
    """
    moments = {moment for one in named.values() for moment in one.moments}
    for version in {*named, *kept}:
        moments.update(deletion.deleted_at for deletion in store.deletions(version))
    latest = max(map(_day, moments), default=today)
    if latest > today:
        raise RetentionError(
            f"a record is of {latest}, and this clock says {today}. Set the clock right. If it is "
            "right already, the record was written with a wrong one: wait until that day, and "
            f"meanwhile delete by hand what is due ({_GUIDE})"
        )


# What is worked out.


def _rule_that_is_due(
    store: Records,
    version: str,
    one: _Named,
    first_day: date,
    origin: _Origin,
    newest: datetime | None,
    today: date,
    keep: Collection[str],
) -> Rule | Kept:
    """The rule under which this export goes now, or why it stays. The order is the plan's."""
    limit = month_limit(first_day)
    if limit < today + _WEEK:
        return "eighteen-months"
    if one.unfinished:
        return Kept(version, f"an unfinished lock of cycle {one.unfinished[0]} names it")
    if version in keep:
        return Kept(version, "--keep names it")
    for cycle, run_day in sorted(one.cycles.items()):
        over = origin.over.get(cycle)
        why = f": {'; '.join(one.why[cycle])}" if cycle in one.why else ""
        if over is None:
            lacks = "no report" if cycle not in origin.reports else "no report of its result"
            return Kept(version, f"cycle {cycle} uses it and has {lacks} on main{why}")
        until = _last_held_day(over, run_day)
        if today <= until:
            return Kept(version, f"cycle {cycle} uses it, so it stays through {until}{why}")
    if any(run.run_at == newest for run in one.counts):
        return Kept(version, "the last count read it")
    if one.waiting:
        return Kept(version, _not_monitored(one.waiting[0]), waits=True)
    counts = [path.name for path in store.counts_of(version) if path.name not in one.counts_files]
    if counts:
        return Kept(version, f"no score run names its {counts[0]}, so a run may be missing here")
    if not one.hashes and not one.cycles and not _counted_since(store, version, newest):
        return Kept(version, "no record names it, and no count came after it")
    return "after-report" if one.cycles else "next-count"


def _not_monitored(count: CountRun) -> str:
    return f"the count of {count.run_date} of cycle {count.cycle} is not monitored yet"


def _with_waiting(kept: Kept, one: _Named, newest: datetime | None) -> Kept:
    """Name a count that waits for monitor also when something else holds the export.

    Once a report is written it is too late to monitor. The last count was only just made.
    """
    waiting = [count for count in one.waiting if count.run_at != newest]
    if kept.waits or not waiting:
        return kept
    return Kept(kept.data_version, f"{kept.reason}. Also {_not_monitored(waiting[0])}", waits=True)


def _counted_since(store: Records, version: str, newest: datetime | None) -> bool:
    written = max(map(_written, store.export_folder(version).iterdir()))
    return newest is not None and written < newest


def _files(store: Records, version: str, one: _Named, kept: Collection[str]) -> tuple[str, ...]:
    """The files of an export and those made from it that are there, the matches last."""
    made = (path for folder in sorted(one.folders) for path in store.made_from(folder))
    exports = store.export_folder(version)
    names = sorted(kept, key=lambda name: (name == MATCHES_FILE, name))
    return tuple(
        path.relative_to(store.root).as_posix()
        for path in (*made, *(exports / name for name in names))
    )


def _matches_sha256(store: Records, version: str, one: _Named) -> str:
    """The hash that the records give, or for an export that none names, that of its file."""
    if len(one.hashes) > 1:
        raise RetentionError(
            f"two exports of the records have the data version {version}. "
            f"Delete both by hand, with what was made from them ({_GUIDE})"
        )
    if one.hashes:
        return next(iter(one.hashes))
    path = store.export_folder(version) / MATCHES_FILE
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _first_day(store: Records, version: str, one: _Named) -> date:
    """The earliest day that a record gives for an export, or that of its files.

    A deletion ends a reading of an export. What was read or written after it is a new one,
    whose days alone count. Without that, the files are what a deletion that stopped has left,
    and it took the counts that gave the day. So its record gives it. Only exported_at counts
    whenever it was, because it says when the export was made.
    """
    folder = store.export_folder(version)
    exported = set(_exported(store, version))
    moments = one.moments | exported
    if deletions := store.deletions(version):
        last = deletions[-1]
        if folder.is_dir():
            moments.update(map(_written, folder.iterdir()))
        later = {moment for moment in moments if moment > last.deleted_at}
        days = set(map(_day, later | exported))
        return min(days if later else days | {last.first_day})
    return _day(min(moments or map(_written, folder.iterdir())))


def _written(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, UTC)


def _undated(store: Records) -> Iterator[str]:
    """The files that can hold a code and that no record dates, with what to do."""
    for path in store.strangers():
        yield (
            f"{path} has a name that this command does not know, so no rule can delete it. Look at "
            "it, and give it its right name, move it out of the records folder or delete it by hand"
        )
    for cycle in store.cycles():
        for folder in store.unlogged_runs(cycle):
            yield (
                f"{folder} has files of a score run and no run.json. {_FROM_BACKUP}, or delete "
                "the folder by hand"
            )
        for commit in store.pending(cycle):
            folder = store.lock_folder(cycle, commit)
            if store.made_from(folder) and not is_there(folder / LOCK_FILE):
                yield (
                    f"{folder} has the history of a lock of cycle {cycle} that stopped, and no "
                    "lock record. Run open-eval lock again, or delete the folder by hand"
                )


def _exported(store: Records, version: str) -> Iterator[datetime]:
    """The exported_at in each kept file of counts that this version can read."""
    matches = store.export_folder(version) / MATCHES_FILE
    if not matches.is_file():
        return
    data = matches.read_bytes()
    for path in store.counts_of(version):
        try:
            moment = parse_counts(path.read_bytes(), Export(data)).exported_at
        except UnreadableCountsError as error:
            moment = error.exported_at
        except WindowCountsError:
            moment = None
        if moment is not None and moment.utcoffset() is not None:
            yield moment


# The command.


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "delete-exports", help="list the exports that no rule needs any more, or delete them"
    )
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.add_argument(
        "--repo",
        type=Path,
        required=True,
        help="a checkout whose origin has the reports, the plans and the lock tags",
    )
    parser.add_argument(
        "--keep",
        action="append",
        default=[],
        metavar="DATA_VERSION",
        help="keep this export, as one that a value is being fitted on. It can be given more "
        "than once, and it does not go past 18 months",
    )
    parser.add_argument(
        "--delete", action="store_true", help="delete the exports that are due, for good"
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    try:
        return _list_or_delete(args)
    except RetentionError:
        raise
    except (OpenEvalError, OSError) as error:
        # A check of another module refused, and does not say what it means here.
        raise RetentionError(f"{str(error).rstrip('.')}. {_way_out(error)}") from error


def _way_out(error: Exception) -> str:
    match error:
        case GitError() | CheckoutError():
            return "Check that origin can be reached from the checkout, and run this again"
        case ScoreError():
            return (
                "Is --repo a checkout of the right repository? If it is, a record is not the one "
                f"that was published. {_FROM_BACKUP}"
            )
        case EndedError():
            return "Nothing is deleted until main has a right one. Ask the maintainer"
        case CyclePlanError():
            return "Run this from a checkout of the newest main, which reads every plan"
        case _:
            return (
                f"When a file is damaged or away: {_FROM_BACKUP[0].lower()}{_FROM_BACKUP[1:]}. "
                "Without a good copy, delete a damaged file of an export by hand and leave its "
                f"folder. For a damaged record see {_GUIDE}"
            )


def _list_or_delete(args: argparse.Namespace) -> int:
    store, found = read_retention(args.records, args.repo, keep=args.keep)
    say(f"This goes by the clock of this computer: today is {found.today} in UTC.")
    # No check can tell a fork with an old main from the right repository.
    if found.origin is None:
        where = "the address of origin cannot be shown without a doubt. See git remote -v"
    else:
        where = f"origin is {found.origin}"
    say(f"The plans and reports are those of main at {found.main[:12]}, and {where}.")
    for one in found.kept:
        say(f"kept: export {one.data_version}: {one.reason}")
    tried: list[str] = []
    try:
        for deletion in found.due:
            if args.delete:
                _delete(args, deletion, tried)
            say(
                f"{'deleted' if args.delete else 'due'}: export {deletion.data_version} of "
                f"{deletion.first_day}: {RULES[deletion.rule]}"
            )
            for name in deletion.files:
                say(f"- {name}")
    finally:
        if args.delete:
            # One that stopped at its last step is gone too, and no later run names it.
            gone = [one for one in tried if not is_there(store.export_folder(one) / MATCHES_FILE)]
        else:
            gone = [one.data_version for one in found.due]
        if gone:
            say(
                "This command cannot reach other copies. Delete these exports also in the folders "
                f"that they came in and in the encrypted backup: {', '.join(gone)}"
            )
    if not found.due:
        say("no export is due")
    elif not args.delete:
        say("Nothing was deleted. Run this again with --delete to delete what is due.")
    problems = list(found.stuck)
    if versions := ", ".join(one.data_version for one in found.kept if one.waits):
        problems.append(
            f"monitor still has to handle a count of {versions}. Run open-eval monitor, and then "
            "this again"
        )
    if problems:
        raise RetentionError(". ".join(problems))
    return 0


def _delete(args: argparse.Namespace, deletion: Deletion, tried: list[str]) -> None:
    """Delete one export, unless what was written since the list was made still needs it."""
    version = deletion.data_version
    # An export of --keep can have gone at its 18 months, just before this one.
    kept = open_records(args.records).exports()
    keep = [one for one in args.keep if one in kept]
    store, now = read_retention(args.records, args.repo, keep=keep)
    found = [one for one in now.due if one.data_version == version and one.files == deletion.files]
    if not found:
        raise RetentionError(
            f"the records changed since the list was made, and export {version} is not due as it "
            "was. It stays. Run this again when no other command runs"
        )
    tried.append(version)
    store.delete_export(found[0])
