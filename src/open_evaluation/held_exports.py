# SPDX-License-Identifier: AGPL-3.0-or-later
"""List the exports that are kept, and the records that still name each one.

This list does not say when one can go. METHOD.md section 14 has the rules, and
open-eval delete-exports applies them.
"""

import argparse
import contextlib
import os
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .count import read_runs
from .cycle_plan import cycle_label, parse_cycle_plan
from .dataset import MATCHES_FILE
from .lock_record import LockRecord
from .output import say
from .paths import checkout_top, git
from .records import Export, Records, RecordsError, counts_file, estimates_file, open_records
from .run_record import read_run_records
from .source import files_at
from .typed_json import decode
from .window_counts import UnreadableCountsError, WindowCountsError, parse_counts

_LOCK_TAG = re.compile("refs/tags/cycle-([0-9]{2,})-lock")


@dataclass(frozen=True)
class Held:
    """The kept exports by data version, each with what names it.

    missing says which named export is not here in full, and what names it. deleted says
    the same of each one that a rule had deleted. unread are the locked cycles whose tag is
    not in the checkout that was given.
    """

    exports: Mapping[str, tuple[str, ...]]
    missing: tuple[str, ...]
    unread: tuple[int, ...] = ()
    deleted: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Use:
    """A record that names an export, and the files of it that the record names."""

    name: str
    data_version: str
    files: tuple[str, ...]


def read_held(records: Records, repo: Path | None = None) -> Held:
    """What the records folder holds. With repo, the plans in its lock tags count too."""
    if not records.root.is_dir():
        raise RecordsError(f"{records.root} is not a folder")
    uses = list(_uses(records))
    unread: tuple[int, ...] = ()
    if repo is not None:
        plans = _locked_plans(checkout_top(repo))
        uses += _fits(plans)
        unread = tuple(cycle for cycle in records.locked_cycles() if cycle not in plans)
    kept = records.exports()
    problems = [(use, _missing(use, kept.get(use.data_version))) for use in uses]
    gone = {use.data_version: records.deleted(use.data_version) for use in uses}
    missing = tuple(
        problem for use, problem in problems if problem and gone[use.data_version] is None
    )
    for use, problem in problems:
        if problem and gone[use.data_version] is None:
            records.check_deleted(records.export_folder(use.data_version) / MATCHES_FILE)
    return Held(
        exports={
            version: tuple(use.name for use in uses if use.data_version == version)
            for version in kept
        },
        missing=missing,
        unread=unread,
        deleted=tuple(told for told in gone.values() if told is not None),
    )


def _uses(records: Records) -> Iterator[_Use]:
    for cycle in records.cycles():
        for run in read_runs(records, cycle):
            yield _Use(f"the count of cycle {cycle} on {run.run_date}", run.data_version, _files())
        for finished, _, data in locks_of(records, cycle):
            name = "the lock" if finished else "an unfinished lock"
            lock = decode(LockRecord, data)
            yield _Use(f"{name} of cycle {cycle}", lock.data_version, _files())
        for number, run in read_run_records(records, cycle).items():
            name = f"run {number} of cycle {cycle} ({run.kind}), {run.started_at.date()}"
            yield _Use(name, run.data_version, _files(run.counts_sha256, run.estimates_sha256))


def export_times(store: Records, version: str) -> Iterator[datetime]:
    """When an export was made: the exported_at of each kept file of counts that can be read."""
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


def locks_of(records: Records, cycle: int) -> Iterator[tuple[bool, Path, bytes]]:
    """The lock record of a cycle and its unfinished ones: whether finished, folder and bytes."""
    if cycle in records.locked_cycles():
        yield True, records.lock_folder(cycle), records.lock(cycle)
    for commit in records.pending(cycle):
        # A lock can have stopped before its record was written.
        with contextlib.suppress(FileNotFoundError):
            data = records.pending_lock(cycle, commit)
            yield False, records.lock_folder(cycle, commit), data


def _files(
    counts_sha256: str | None = None, estimates_sha256: str | None = None
) -> tuple[str, ...]:
    """The files of an export whose record has these hashes of what is beside its matches."""
    counts = () if counts_sha256 is None else (counts_file(counts_sha256),)
    estimates = () if estimates_sha256 is None else (estimates_file(estimates_sha256),)
    return (MATCHES_FILE, *counts, *estimates)


def _locked_plans(top: Path) -> dict[int, bytes | None]:
    """The cycle.json of every lock tag in this repository. Nothing is asked of the remote."""
    listed = git(top, "for-each-ref", "--format=%(refname)", "refs/tags/cycle-*-lock")
    plans = {}
    for ref in os.fsdecode(listed).splitlines():
        tag = _LOCK_TAG.fullmatch(ref)
        if tag is not None:
            name = f"cycles/{tag[1]}/cycle.json"
            plans[int(tag[1])] = files_at(top, ref, name).get(name)
    return plans


def _fits(plans: Mapping[int, bytes | None]) -> Iterator[_Use]:
    for cycle, data in plans.items():
        if data is None:
            raise RecordsError(f"the tag cycle-{cycle_label(cycle)}-lock has no cycle.json")
        fitted = parse_cycle_plan(data, cycle).fitted_value
        if fitted is not None:
            name = f"the fitted value in the plan of cycle {cycle}"
            yield _Use(name, fitted.data_version, (MATCHES_FILE,))


def _missing(use: _Use, kept: frozenset[str] | None) -> str | None:
    named = f"export {use.data_version} is named by {use.name}, and it"
    if kept is None:
        return f"{named} is not here"
    gone = [name for name in use.files if name not in kept]
    return f"{named} has no {' and no '.join(gone)} here" if gone else None


def register(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    parser = commands.add_parser(
        "exports", help="list the exports that are kept and the records that name each one"
    )
    parser.add_argument("--records", type=Path, required=True, help="the private records folder")
    parser.add_argument(
        "--repo",
        type=Path,
        help="a folder in the checkout, to read from its lock tags which export a fitted value "
        "was made on",
    )
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    held = read_held(open_records(args.records), args.repo)
    for version, names in held.exports.items():
        say(f"export {version}:")
        for name in names or ("no record here names it",):
            say(f"- {name}")
    for problem in held.missing:
        say(f"missing: {problem}")
    for told in held.deleted:
        say(f"deleted: {told}")
    if args.repo is None:
        say("No plan was read, so an export that a value was fitted on is not marked. Give --repo.")
    else:
        say(
            "Plans that are merged and not locked were not read. The export that one of them was "
            "fitted on is still needed."
        )
    for cycle in held.unread:
        say(
            f"The plan of cycle {cycle} was not read, because the checkout has no tag "
            f"cycle-{cycle_label(cycle)}-lock. Run git fetch --tags there."
        )
    say(
        f"{len(held.exports)} kept. This list does not say which export can be deleted: open-eval "
        "delete-exports lists those that no rule needs any more (METHOD.md, section 14). That of a "
        "count is needed until open-eval monitor has handled that count, and for longer when it "
        "set a stopping date or reached a checkpoint."
    )
    return 0
