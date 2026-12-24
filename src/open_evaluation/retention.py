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
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from . import OpenEvalError
from .clock import Clock, utc_now
from .commits import check_addresses, fetch, remote_refs
from .count import CountRun, read_runs
from .cycle_plan import cycle_label, parse_cycle_plan
from .dataset import MATCHES_FILE
from .held_exports import locks_of
from .lock_record import LockRecord
from .monitor import has_report
from .monitor_record import counts_to_monitor
from .output import say
from .paths import checkout_top, git
from .records import RULES, Deletion, Export, Records, RecordsError, Rule, open_records
from .releases import read_score_records
from .run_record import RunRecord, first_scoring_run, read_run_records, run_of_result
from .score_sources import MAIN, CycleNames
from .source import files_at
from .typed_json import decode
from .window_counts import UnreadableCountsError, WindowCountsError, parse_counts

DAYS_AFTER_REPORT = 90
MONTHS = 18
_WEEK = timedelta(days=7)
_LOCK_TAG = re.compile("refs/tags/cycle-([0-9]{2,})-lock")
_PLAN = re.compile("cycles/([0-9]{2,})/cycle\\.json")
_REPORT = re.compile("cycles/([0-9]{2,})/(?:deviation-[1-9][0-9]*/)?report\\.md")


class RetentionError(OpenEvalError):
    """What can be deleted cannot be told for sure, or something has to be done first."""


@dataclass(frozen=True)
class Kept:
    """An export that stays, and why. waits says that only monitor holds it."""

    data_version: str
    reason: str
    waits: bool = False


@dataclass(frozen=True)
class Retention:
    due: tuple[Deletion, ...]
    kept: tuple[Kept, ...]


@dataclass
class _Named:
    """What the records and the plans say of one export.

    cycles are those that use it, each with the last day on which a run of it read the
    export. A count uses it only until the next one.
    """

    hashes: set[str] = field(default_factory=set)
    days: set[date] = field(default_factory=set)
    cycles: dict[int, date | None] = field(default_factory=dict)
    counts: list[CountRun] = field(default_factory=list)
    waiting: list[CountRun] = field(default_factory=list)
    unfinished: list[int] = field(default_factory=list)
    folders: set[Path] = field(default_factory=set)

    def use(self, cycle: int, run_day: date | None = None) -> None:
        days = [day for day in (self.cycles.get(cycle), run_day) if day is not None]
        self.cycles[cycle] = max(days, default=None)


@dataclass(frozen=True)
class _Origin:
    """What origin's main and its lock tags say. reports are the last ones, by cycle."""

    reports: Mapping[int, date]
    fitted: Collection[tuple[int, str]]
    results: Mapping[int, str]


def last_report(top: Path, main: str, cycle: int) -> date | None:
    """The UTC date on which the last report of a cycle came onto main, or None without one.

    main is a commit of it that is here with its whole history. The date is that of the
    commit on main that brought the report, also when it was written long before.
    """
    folder = CycleNames(cycle).folder
    there = [name for name in files_at(top, main, folder) if _REPORT.fullmatch(name)]
    if not there:
        return None
    if git(top, "rev-parse", "--is-shallow-repository").strip() != b"false":
        raise RetentionError(
            f"{top} is a shallow checkout, which does not say when a report came onto main. "
            "Run git fetch --unshallow there"
        )
    log = ("log", "--first-parent", "-m", "--no-renames", "--diff-filter=A", "--format=%cI")
    found = git(top, *log, main, "--", *there).decode().split()
    if not found:
        raise RetentionError(f"no commit of main brought a report of cycle {cycle}")
    return max(datetime.fromisoformat(one).astimezone(UTC).date() for one in found)


def last_day_after_report(day: date) -> date:
    """The last day on which the export of a report from this day is still held."""
    return day + timedelta(days=DAYS_AFTER_REPORT)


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
        raise RetentionError("the clock gives no time zone")
    today = now.astimezone(UTC).date()
    store = open_records(records)
    if not store.root.is_dir():
        raise RecordsError(f"{store.root} is not a folder")
    store.check_exports_folder()
    kept = store.exports()
    for version in keep:
        if version not in kept:
            raise RetentionError(f"--keep {version}: no export with this data version is kept")
    origin = _read_origin(checkout_top(repo), store)
    named = _read_named(store, origin)
    _check_there(store, named, kept)
    _check_clock(named, today)
    due, stay = [], []
    newest = max(
        (run.run_at for one in named.values() for run in one.counts),
        default=None,
    )
    for version in sorted(kept.keys() | named.keys()):
        one = named.get(version, _Named())
        files = _files(store, version, one, kept.get(version, frozenset()))
        if not files:
            continue
        first_day = _first_day(store, version, one, today)
        rule = _rule_that_is_due(store, version, one, first_day, origin, newest, today, keep)
        if isinstance(rule, Kept):
            stay.append(rule)
            continue
        deletion = Deletion(
            data_version=version,
            matches_sha256=_matches_sha256(store, version, one),
            first_day=first_day,
            deleted_on=today,
            rule=rule,
            files=files,
        )
        store.check_deletion(deletion)
        due.append(deletion)
    return store, Retention(tuple(due), tuple(stay))


# What is read.


def _read_origin(top: Path, store: Records) -> _Origin:
    check_addresses(top)
    refs = remote_refs(top, MAIN, "refs/tags/cycle-*")
    if MAIN not in refs:
        raise RetentionError("the remote origin has no branch main")
    main = refs[MAIN]
    fetch(top, MAIN)
    tags = {
        int(tag[1]): (name, commit)
        for name, commit in refs.items()
        if (tag := _LOCK_TAG.fullmatch(name))
    }
    _check_tags(top, store, tags)
    results = {
        cycle: scored.record.matches_sha256
        for cycle, scored in read_score_records(top, refs).items()
    }
    fitted = set()
    on_main = files_at(top, main, "cycles")
    reported = {int(found[1]) for name in on_main if (found := _REPORT.fullmatch(name))}
    plans = [(name, on_main, "main") for name in on_main if _PLAN.fullmatch(name)]
    for cycle, (_, commit) in tags.items():
        name = f"{CycleNames(cycle).folder}/cycle.json"
        files = files_at(top, commit, name)
        if name not in files:
            raise RetentionError(f"the tag cycle-{cycle_label(cycle)}-lock has no {name}")
        plans.append((name, files, f"the tag cycle-{cycle_label(cycle)}-lock"))
    for name, files, _ in plans:
        cycle = int(_PLAN.fullmatch(name)[1])
        value = parse_cycle_plan(files[name], cycle).fitted_value
        if value is not None:
            fitted.add((cycle, value.data_version))
    reports = {}
    for cycle in sorted(reported):
        day = last_report(top, main, cycle)
        if day is not None:
            reports[cycle] = day
    _check_records(store, tags.keys(), reports.keys() | results.keys())
    return _Origin(reports, fitted, results)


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
                "Is this the right repository?"
            )
        # A lock that stopped after its push has its record under another name.
        if tags[cycle][1] not in store.pending(cycle):
            raise RetentionError(
                f"origin has a lock of cycle {cycle}, and {store.root} has none. Is its disk there?"
            )


def _check_records(store: Records, tagged: Collection[int], published: Collection[int]) -> None:
    """Refuse records of which a part seems to be away, because what it names is then unknown."""
    locked = set(store.locked_cycles())
    for cycle in sorted({*store.cycles(), *published, *tagged}):
        counts, runs = store.counts(cycle), store.runs(cycle)
        missing = None
        if cycle + 1 in tagged and not counts:
            missing = "count"
        elif cycle in published and not runs:
            missing = "score run"
        elif (counts or runs) and cycle not in locked:
            missing = "lock"
        if missing is not None:
            raise RetentionError(
                f"{store.root} has no {missing} of cycle {cycle}, and there was one. "
                "Is its disk there?"
            )


def _read_named(store: Records, origin: _Origin) -> dict[str, _Named]:
    """Every export that a record or a plan names, with all that decides when it can go."""
    named: dict[str, _Named] = {}

    def of(version: str, sha256: str | None = None, day: date | None = None) -> _Named:
        one = named.setdefault(version, _Named())
        if sha256 is not None:
            one.hashes.add(sha256)
        if day is not None:
            one.days.add(day)
        return one

    for cycle in store.cycles():
        for count in read_runs(store, cycle):
            of(count.data_version, count.matches_sha256, count.run_date).counts.append(count)
        if cycle in store.locked_cycles() and not has_report(store, cycle):
            handled = len(store.monitoring(cycle))
            for count in counts_to_monitor(store, cycle)[handled:]:
                of(count.data_version).waiting.append(count)
        for finished, folder, data in locks_of(store, cycle):
            lock = decode(LockRecord, data)
            one = of(lock.data_version, lock.matches_sha256, lock.lock_date)
            one.folders.add(folder)
            if finished:
                one.use(cycle)
            else:
                one.unfinished.append(cycle)
        runs = read_run_records(store, cycle)
        for number, run in runs.items():
            day = run.started_at.astimezone(UTC).date()
            one = of(run.data_version, run.matches_sha256, day)
            one.folders.add(store.run_folder(cycle, number))
            one.use(cycle, day)
        compared = _compared(runs, origin.results.get(cycle))
        if compared is not None:
            # The report of the next cycle compares this window with it.
            of(compared.data_version).use(cycle + 1)
    for cycle, version in origin.fitted:
        of(version).use(cycle)
    return named


def _compared(runs: Mapping[int, RunRecord], result: str | None) -> RunRecord | None:
    """The run whose export a score of the next cycle reads, as read_earlier chooses it."""
    return run_of_result(runs, result) or first_scoring_run(runs) or next(iter(runs.values()), None)


def _check_there(
    store: Records, named: Mapping[str, _Named], kept: Mapping[str, frozenset[str]]
) -> None:
    """Refuse a folder of exports whose disk may be away."""
    if any(kept.values()):
        return
    for version, one in named.items():
        if one.hashes and store.deleted(version) is None:
            raise RetentionError(
                f"{store.root / 'exports'} holds no export, and no deletion of {version} is "
                "recorded. Is its disk there?"
            )


def _check_clock(named: Mapping[str, _Named], today: date) -> None:
    latest = max((day for one in named.values() for day in one.days), default=today)
    if latest > today:
        raise RetentionError(f"a record is of {latest}, and this clock says {today}")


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
        reported = origin.reports.get(cycle)
        if reported is None:
            return Kept(version, f"cycle {cycle} uses it and has no report on main")
        # A run after the last report has a report of its own to come.
        until = last_day_after_report(max(reported, run_day or reported))
        if today <= until:
            return Kept(version, f"cycle {cycle} uses it, so it stays through {until}")
    if any(run.run_at == newest for run in one.counts):
        return Kept(version, "the last count read it")
    if one.waiting:
        waiting = one.waiting[0]
        return Kept(
            version,
            f"the count of {waiting.run_date} of cycle {waiting.cycle} is not monitored yet",
            waits=True,
        )
    if not one.hashes and not one.cycles and not _counted_since(store, version, newest):
        return Kept(version, "no record names it, and no count came after it")
    return "after-report" if one.cycles else "next-count"


def _counted_since(store: Records, version: str, newest: datetime | None) -> bool:
    written = max(path.stat().st_mtime for path in store.export_folder(version).iterdir())
    return newest is not None and datetime.fromtimestamp(written, UTC) < newest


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
        raise RetentionError(f"two exports of the records have the data version {version}")
    if one.hashes:
        return next(iter(one.hashes))
    path = store.export_folder(version) / MATCHES_FILE
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        raise RetentionError(
            f"{path} is not there, and no record names the export of the files beside it"
        ) from None


def _first_day(store: Records, version: str, one: _Named, today: date) -> date:
    """The earliest day that a record gives for an export, or that of its files."""
    days = set(one.days) | set(_exported(store, version))
    # A deletion that stopped today took the counts, and they gave the day.
    days |= {gone.first_day for gone in store.deletions(version) if gone.deleted_on == today}
    if not days:
        folder = store.export_folder(version)
        days = {
            datetime.fromtimestamp(path.stat().st_mtime, UTC).date() for path in folder.iterdir()
        }
    return min(days)


def _exported(store: Records, version: str) -> Iterator[date]:
    """The day of exported_at in each kept file of counts that this version can read."""
    folder = store.export_folder(version)
    matches = folder / MATCHES_FILE
    if not matches.is_file():
        return
    data = matches.read_bytes()
    for path in sorted(folder.glob("window_counts-*.json")):
        try:
            moment = parse_counts(path.read_bytes(), Export(data)).exported_at
        except UnreadableCountsError as error:
            moment = error.exported_at
        except WindowCountsError:
            moment = None
        if moment is not None and moment.utcoffset() is not None:
            yield moment.astimezone(UTC).date()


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
    store, found = read_retention(args.records, args.repo, keep=args.keep)
    for one in found.kept:
        say(f"kept: export {one.data_version}: {one.reason}")
    for deletion in found.due:
        if args.delete:
            store.delete_export(deletion)
        say(
            f"{'deleted' if args.delete else 'due'}: export {deletion.data_version} of "
            f"{deletion.first_day}: {RULES[deletion.rule]}"
        )
        for name in deletion.files:
            say(f"- {name}")
    if not found.due:
        say("no export is due")
    else:
        versions = ", ".join(one.data_version for one in found.due)
        say(
            "This command cannot reach other copies. Delete these exports also in the folders "
            f"that they came in and in the encrypted backup: {versions}"
        )
        if not args.delete:
            say("Nothing was deleted. Run this again with --delete to delete what is due.")
    if any(one.waits for one in found.kept):
        versions = ", ".join(one.data_version for one in found.kept if one.waits)
        raise RetentionError(
            f"only monitor still holds {versions}. Run open-eval monitor, and then this again"
        )
    return 0
